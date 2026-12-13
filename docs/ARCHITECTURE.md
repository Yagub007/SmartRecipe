# SmartRecipe — Technical Architecture

## 1. System architecture

```
┌──────────────── iPhone / Android (Expo SDK 58, one TypeScript codebase) ────────────────┐
│ Expo Router (native tabs + native stack) · TanStack Query (server cache) · RHF + Zod      │
│ AuthContext ── refresh token in Keychain/Keystore (expo-secure-store), access token in RAM │
│ api/client.ts ── fetch + Bearer JWT + single-flight token refresh on 401                   │
└───────────────────────────────────────┬──────────────────────────────────────────────────┘
                                        │ HTTPS/JSON  (EXPO_PUBLIC_API_URL)
┌───────────────────────────────────────▼──────────────────────────────────────────────────┐
│ Django 5.2 + Django REST Framework  (config.settings.dev / prod / test)                   │
│  apps.accounts         User (email login), restrictions, exclusions, JWT (SimpleJWT)      │
│  apps.catalog          Ingredient, aliases, allergens, recipes, favourites, interactions  │
│     ├ normalization.py   Ukrainian name normalisation + synonym/inflection resolver       │
│     ├ units.py           safe unit conversions                                            │
│     └ dietary.py         DETERMINISTIC SAFETY LAYER (single authority on allergens)       │
│  apps.pantry           UserIngredient, ShoppingListItem (+ merge/de-dup services)         │
│  apps.recommendations                                                                      │
│     ├ availability.py    pantry vs. recipe (quantity-aware)                               │
│     ├ scoring.py         explainable weighted score                                       │
│     ├ query_parser.py    rule-based NL parser (always on)                                 │
│     ├ engine.py          candidate building + evaluation (shared by all endpoints)        │
│     ├ pipeline.py        ML/LLM-assisted orchestration + validation                       │
│     ├ llm/               provider abstraction (Local ML · OpenAI · Mock), schemas, client │
│     └ ml/                OWN MODELS: query classifier, learning-to-rank, explanations,    │
│                          recipe similarity, datasets, training (train_models)             │
│  apps.planner          weekly meal plan + combined shopping list                         │
└───────────────────────────────────────┬──────────────────────────────────────────────────┘
                                        │
                              PostgreSQL 14+      ml_artifacts/*.joblib      OpenAI API (optional)
```

## 2. Database model

| Model | Key fields | Notes |
|---|---|---|
| `User` | email (unique, login), name, preferred_cooking_time, default_servings | PBKDF2 password hashing |
| `Ingredient` | name, normalized_name (unique), category, default_unit, animal_origin, allergen_info_verified, grams_per_piece, density_g_per_ml, assumed_available | canonical ingredient |
| `IngredientAlias` | ingredient FK, alias, normalized_alias (unique) | synonyms and case forms: «томат», «помідори» → Помідор |
| `IngredientAllergen` | ingredient FK, allergen, presence (`contains` / `may_contain`) | explicit allergen relationship |
| `DietaryRestriction` | code, name, kind (`diet` / `intolerance` / `allergy`), forbidden_allergens[], forbidden_origins[] | rule definition |
| `UserDietaryRestriction` | user, restriction | M2M |
| `UserIngredientExclusion` | user, ingredient, reason (`allergy` / `dislike`) | per-ingredient exclusions |
| `UserIngredient` | user, ingredient (unique per user), quantity, unit, expires_at | pantry |
| `Recipe` | name, slug, description, instructions[], prep/cook time, servings, difficulty, category, image_url, nutrition, nutrition_verified, provenance, source, is_verified, owner, created_at | `owner` set ⇒ private recipe |
| `RecipeIngredient` | recipe, ingredient, quantity (null = «за смаком»), unit, is_optional | |
| `FavoriteRecipe` | user, recipe (unique) | |
| `RecipeInteraction` | user, recipe, kind (view / cooked / favorite / dismiss) | feeds the history component of the score |
| `ShoppingListItem` | user, ingredient?, name, quantity, unit, is_purchased, source_recipe | persisted, de-duplicated |
| `IngredientSubstitution` | ingredient, substitute, ratio, note | curated «чим замінити» base (67 pairs); offered only after the dietary check |
| `MealPlanEntry` | user, date, meal (`breakfast`/`lunch`/`dinner`/`snack`), recipe, servings | unique per (user, date, meal) |
| `RecommendationRequest` | user, query, filters, parsed_constraints, mode, llm provider/model/status, response snapshot, duration | audit log and history |

## 3. Deterministic safety validation (`catalog/dietary.py`)

Safety is computed **only** from explicit ingredient → allergen and ingredient → origin relations. It is never taken from recipe titles or from LLM text.

For every recipe ingredient *i* and every active rule *r*:

| Condition | Result |
|---|---|
| *i* not found in catalog | **uncertain** (composition unknown) |
| *i* explicitly excluded by user | **violation** |
| origin(*i*) ∈ r.forbidden_origins | **violation** |
| *i* `contains` an allergen ∈ r.forbidden_allergens | **violation** |
| *i* `may_contain` an allergen ∈ r.forbidden_allergens | **uncertain** |
| r has allergen rules and *i*.allergen_info_verified = false | **uncertain** |

Verdict: any violation → `incompatible`. Otherwise any uncertainty → `unverified`. Otherwise `compatible` (or `no_restrictions` when the profile is empty).

**Hard constraint:** a recipe is never recommended if it is `incompatible`, or if any uncertainty comes from an **allergy**-type rule. For diet preferences, `unverified` recipes are shown with a warning label. An optional ingredient (garnish, "for serving") that conflicts with a rule is dropped from the recipe with an explicit note, so it doesn't disqualify the whole dish.

## 4. Unit conversions (`catalog/units.py`)

Supported units: g, kg, ml, l, pcs. Conversions within the same dimension are always allowed. Conversions across dimensions need ingredient data:

- mass ↔ volume requires `density_g_per_ml`;
- pieces ↔ mass requires `grams_per_piece`;
- pieces ↔ volume requires both.

Anything else raises `ConversionError`. The API then rejects the unit, or availability reports `unknown_quantity` (counted as 0.5 coverage). The system never guesses a conversion.

## 5. Recommendation scoring (`recommendations/scoring.py`)

$$
S = 100 \cdot \frac{\sum_{k \in A} w_k\,c_k}{\sum_{k \in A} w_k}, \qquad c_k \in [0,1]
$$

$A$ is the set of **applicable** components. A component that carries no information for the current
request is excluded instead of giving every recipe the same free points (if none apply, $S = 50$).

| k | Component | Formula | Applies when | w |
|---|---|---|---|---|
| R | relevance | with requested ingredients: $0.7\,\frac{h}{n} + 0.3\,soft$; otherwise $soft$ (mean of category / preference / difficulty signals) | the request names ingredients, a category or wishes («ситне», «легке», «швидко») | 0.45 |
| A | availability | $\frac1m\sum_i \min(1, have_i/need_i)$ over required **non-basic** ingredients | the pantry is not empty, or the request says «у мене є …» | 0.30 |
| T | time | 1 if $t \le L$, else $\max(0, 1-\frac{t-L}{L})$ | a time limit exists (request, filter or profile) | 0.15 |
| H | history | $\mathrm{clip}(0.5 + 0.2\,fav + 0.1\min(cooked,3) - 0.35\,dismissed)$ | the user has any interactions | 0.05 |
| F | freshness | $\min(1, e/2)$ | the pantry has items expiring within 3 days | 0.05 |

**Intent filter.** When the request names ingredients and at least one eligible recipe contains any of
them, recipes containing none of them are not shown (`relevance.unrelated_hidden`).

**Wishes vs. pantry.** Ingredients mentioned in the request are *wishes*. They count as available only
after an explicit phrase («у мене є», «маю», «вдома є», «залишилось») in the same sentence, and then get
the status `declared`. With an empty pantry `availability.known = false`, have/missing/coverage are
`null`, and the UI states that availability cannot be established.

**Fixed defects (regression: «курка макарони і сир. хочу щось ситне», empty pantry).** The old formula
returned «Гречка з грибами» first (39/100) because (1) water, an always-available basic, counted as an
available ingredient (17% «availability»); (2) time (no limit → 1.0) and history (no data → 0.5) added
~20 identical points to every recipe; (3) the separate «missing» component double-counted availability;
(4) the requested ingredients were only one of several equal signals inside a 15% component. Now the
matching recipe «Паста з куркою та сиром» scores 100, partial matches follow, unrelated recipes are hidden
(`tests/test_relevance.py`).

Every result returns short user-facing `highlights` («Відповідає вашому запиту: …», «Потрібно докупити 3
інгредієнти», «Приготування — 25 хв») and the exact per-component breakdown (`applicable`, value, weight,
contribution, explanation). The app shows the maths only under «Деталі оцінювання». Dietary compatibility
is **not** a component; it is a filter applied before scoring.

**LLM blend.** When the LLM returns a valid ranking over n items:

$$
S_{final} = (1-\beta)\,S + \beta\cdot 100\left(1-\frac{rank-1}{n}\right), \qquad \beta = 0.25
$$

Items the LLM did not rank get $(1-\beta)S$. Both $S$ and the LLM rank are returned. Every result has `ranking_source` (`llm` / `demo` / `algorithm`) and the response has `ranking.label`, so deterministic results are never presented as AI output. Set `mode: "deterministic"` to compare the pure algorithm against the LLM-assisted ranking on the same request.

## 6. Recommendation pipeline (`recommendations/pipeline.py`)

The pipeline talks to a *provider* through one interface. **The default provider is `local`: SmartRecipe's own
ML models (section 11), offline and free.** OpenAI stays available as an optional provider (`LLM_PROVIDER=openai`);
the steps below are the same for both, and "LLM" in this section means "whichever provider is configured".

1. **Context.** Load pantry, restrictions, exclusions, favourites and interactions.
2. **Parse.** Run the rule-based parser (time, category, «без X», diet phrases, ingredients by n-gram resolution). In parallel, run the LLM structured parse (`ParsedRequest` schema). They are merged with a *union* of restrictions and the *minimum* time limit, so neither parser can remove a safety constraint the other found.
3. **Retrieve** candidates from PostgreSQL: verified catalog recipes plus the user's own private recipes.
4. **Hard filter** with `dietary.evaluate` (section 3).
5. **Score** with availability and the explainable score. The top 8 become LLM candidates.
6. **LLM rank / explain / generate.** The model receives the candidates (with availability) and the forbidden ingredients, and returns JSON (`RankingResponse`) with ranking, reasons, optional tips and at most 2 generated recipes.
7. **Validate.**
   - Output is parsed and validated with Pydantic. On invalid JSON there is one repair attempt, then fallback.
   - Recipe IDs not among the candidates are ignored, so the LLM cannot "promote" an ineligible recipe.
   - Sentences claiming safety («безпечно для алергіків», «без алергенів») are stripped and a warning is returned.
   - Every generated ingredient is resolved to a canonical ingredient. Units must be valid. A quantity without a unit is rejected.
   - Steps and title are scanned for ingredients not in the list. A forbidden one rejects the recipe. Other unlisted mentions produce a warning.
   - Generated recipes over the time limit are rejected.
8. **Re-check** dietary rules on the generated recipe. Availability is recomputed deterministically; LLM claims about it are ignored.
9. **Return** ranked results: score breakdown, reason, available and missing ingredients, diet verdict, source (`catalog` / `generated`) and warnings.

Generated recipes are **never** written to the catalog. A user may save one as a *private, unverified* recipe (`provenance=llm_generated`, `is_verified=False`). Saving is refused if any ingredient is unresolved.

**Robustness.**
- Provider timeout: `LLM_TIMEOUT_SECONDS`.
- Bounded retries with exponential backoff (`LLM_MAX_RETRIES`), for timeouts and transient errors only.
- Auth errors are not retried.
- After the first failure the pipeline stops calling the provider and returns deterministic results with an explicit `llm.status`: `not_configured`, `timeout`, `provider_error`, `auth_error`, `invalid_output` or `demo`.
- Responses are cached by a SHA-256 of provider, model, task and prompt (`LLM_CACHE_TTL_SECONDS`).
- The endpoint is throttled (`30/hour` per user by default).
- Prompts stay on the server and are never returned.

**Provider abstraction.** `LLMProvider.complete_json(system, user, task)` is implemented by `LocalMLProvider`
(own models, default), `OpenAIProvider` (Chat Completions, JSON mode) and `MockProvider` (offline demo, labelled). The local
provider returns JSON in exactly the same schemas (`ParsedRequest`, `RankingResponse`), so its output passes the same
validation (unknown ids ignored, safety claims stripped, union-merge of constraints). For the local provider each candidate in
the `rank` payload additionally carries its feature vector (`needs_features`), the blend weight is `ML_RANK_BLEND` (0.5),
results are labelled `ranking_source = "ml"` («Упорядковано власною ML-моделлю SmartRecipe…»), and it never generates
recipes. Adding a provider means one class plus one branch in `llm/factory.py`.

## 7. Ingredient normalisation (`catalog/normalization.py`)

1. Lower-case. Unify apostrophes (’ ' ` → ʼ). Map common Russian letters (ы→и, ё→е). Strip punctuation.
2. Look up the exact canonical name, then the exact alias.
3. Light Ukrainian stemming of each word (endings such as -и, -і, -ів, -у, -ю, -ого, -ою). Match by stem, but only when the stem is **unambiguous** across the catalog.
4. Free-text extraction scans n-grams longest-first, so «оливкова олія» wins over «олія».

## 8. API

All endpoints are under `/api/`, use JWT Bearer auth (except register, login, refresh and health), return Ukrainian error messages in the form `{detail, errors}`, and are scoped to `request.user`.

| Method | Path | Purpose |
|---|---|---|
| POST | `auth/register/` · `auth/login/` · `auth/refresh/` · `auth/logout/` | auth; refresh rotation + blacklist |
| GET/PATCH | `users/me/` | profile |
| GET | `restrictions/` | all restrictions |
| GET/PUT | `users/restrictions/` | my restrictions `{codes: []}` |
| GET/POST/PATCH/DELETE | `users/exclusions/` | ingredient exclusions |
| GET | `ingredients/?search=` | synonym-aware search |
| GET/POST, PATCH/DELETE | `pantry/`, `pantry/{id}/` | inventory (POST merges duplicates) |
| GET | `pantry/stats/` | totals, expiring, expired |
| GET | `recipes/?search=&category=&max_time=&compatible=1&ordering=` | catalog with per-user diet status and availability |
| GET | `recipes/{id}/?servings=` | detail, scaled quantities |
| POST | `recipes/{id}/interactions/` | `cooked` / `dismiss` |
| GET | `recipes/categories/` | categories with counts |
| GET | `recipes/{id}/similar/?limit=` | «Схожі рецепти» (TF-IDF + cosine), diet-filtered |
| GET | `recipes/{id}/substitutions/` | «Чим замінити» for each ingredient; only diet-compatible substitutes |
| GET | `ingredients/{id}/substitutes/` | safe substitutes for one ingredient |
| GET/DELETE | `meal-plan/?week=YYYY-MM-DD` | the week (Mon–Sun) containing that date / clear it |
| POST, PATCH/DELETE | `meal-plan/entries/`, `meal-plan/entries/{id}/` | put a recipe into a slot (refused if it violates restrictions) |
| POST | `meal-plan/generate/` | fill the week `{week, meals, servings, replace}` (ML ranker if available) |
| GET/POST | `meal-plan/shopping-list/` | combined list for the week minus pantry / add it to the shopping list |
| GET/POST, DELETE | `favorites/`, `favorites/{recipe_id}/` | favourites |
| POST | `recommendations/` | main pipeline `{query, max_time, category, mode, allow_generation, servings}` |
| GET | `recommendations/featured/` | deterministic home-screen picks (no LLM cost) |
| GET | `recommendations/llm-status/` | whether AI ranking is configured (no provider call, no secrets) |
| GET | `recommendations/ml-metrics/` | metrics of the trained local models («Аналітика ML») |
| GET | `recommendations/history/`, `recommendations/{id}/` | history |
| POST | `recommendations/{id}/save-generated/` | save an AI idea as a private unverified recipe |
| GET/POST, PATCH/DELETE | `shopping-list/`, `shopping-list/{id}/` | shopping list (merging) |
| POST | `shopping-list/from-recipe/` | add only the *deficit* of missing ingredients |
| POST | `shopping-list/move-to-pantry/`, `shopping-list/clear-purchased/` | bulk actions |

## 9. Test scenarios (backend/tests, 222 tests, `pytest`)

| File | What it covers |
|---|---|
| `test_auth.py` | registration (Ukrainian validation, weak or duplicate password and email), hashing, login, refresh rotation, logout blacklisting, protected endpoints |
| `test_isolation.py` | users cannot read or modify another user's pantry, shopping list, favourites, history, private recipes, restrictions or exclusions |
| `test_normalization.py` | помідор/помідори/томат, case forms, unknown names, sentence extraction, ambiguous stems |
| `test_units.py` | mass and volume conversions, density and piece-weight rules, refusal of unsupported conversions |
| `test_dietary.py` | vegetarian, vegan, lactose-free, gluten-free (may-contain → unverified), nut, egg and dairy allergies, incomplete data, unknown ingredients, exclusions, no title inference |
| `test_availability.py` | full, partial and missing; conversion; unknown quantity; «за смаком»; optional; assumed; scaling; expiry |
| `test_scoring.py` | bounds, monotonicity, time penalty, breakdown sums, non-applicable components, relevance dominance, custom and negative weights, diet not weighted |
| `test_relevance.py` | chicken/pasta/cheese regression, empty pantry honesty, wishes vs «у мене є», Ukrainian inflections, accurate missing counts, score consistency, LLM vs algorithm labelling, generated-recipe relevance, llm-status endpoint |
| `test_dietary_safety.py` | milk (aliases), egg (may-contain, compound), nut, gluten, vegan, multiple restrictions, unknown ingredients, generated recipes, LLM safety claims |
| `test_llm.py` | missing credentials, valid ranking blend, merged parse, invalid JSON → repair → fallback, schema violations, unknown IDs, safety-claim stripping, timeout retries (bounded), auth error not retried, SDK error mapping, caching, generated-recipe validation (forbidden, unknown, steps mention, time limit, unit), save-generated, mock labelling |
| `test_ml.py` | dataset validity, seeded augmentation, disjoint splits, time/servings extraction, classifier paraphrases and «без цибулі» ≠ diet, classifier ≥ rules, NDCG/P@k by hand, **exact contribution decomposition**, reproducible simulation and training, learned > baseline, Ukrainian templates without safety claims, local provider end-to-end, ML parse adds «рослинна → веган», allergy safety unaffected by ML, llm-status / ml-metrics endpoints, **fallback** on missing, corrupt or foreign-schema model files and on runtime model errors, taste features use only the user's own history |
| `test_foodcom.py` | Food.com loader on a tiny file in the Kaggle layout: tag → category, unrated reviews dropped, one positive per query at varying positions, taste features reflect history, missing files → no real data, grouped CV tuning |
| `test_features.py` | similar recipes (order, shared ingredients, diet filter, no private leaks); **every substitute passes `dietary.evaluate`** for 5 restriction sets, conflicts flagged, may-contain never offered, exclusions respected, pantry first; meal planner (slots, replace, refusal of incompatible recipes, conflict after profile change, 21-slot generation without consecutive repeats, keep vs replace, ML ranker used), combined shopping list (scaling, summing, unit conversion, pantry subtraction, merge into shopping list), **isolation** of plans and private recipes, auth |
| `test_api.py` | pantry CRUD, merge and stats; ingredient search; recipe filters and scaling; favourites; interactions; shopping list (deficit, de-dup, move to pantry); recommendation endpoint and history; allergy users get only `compatible` results |

External LLM calls are always mocked: scripted `FakeProvider` objects, or the OpenAI SDK patched at the client boundary.
ML tests train their own small model once per session in `--quick` mode without Food.com (`tests/conftest.py`, seed 7, ~3 s); the test settings point
`ML_MODEL_PATH` at a non-existent file so no test depends on the developer's trained artifact.

## 10. Cross-platform implementation

- One TypeScript codebase for iOS and Android with Expo Router file-based routing (`src/app`).
- Native tab bar (`expo-router/native-tabs`): UIKit tab bar on iOS, Material on Android. Icons are SF Symbols on iOS and Material Symbols on Android (`expo-symbols`).
- Native stack with large titles, transparent headers on recipe screens, and modals for the pantry editor and exclusions.
- Safe areas (`react-native-safe-area-context`), `KeyboardAvoidingView` with interactive dismissal, iOS haptics, restrained Reanimated entering and layout animations.
- Design tokens in `src/theme`: ~90% white surfaces, deep-green accent `#18372A`, sage, native system font with an iOS-style type scale. Shared components: `Screen`, `ListGroup/ListRow`, `Pill/Segmented`, `RecipeImage`, `RecipeTile/RecipeRow`, `RecommendationResult`, `ScoreDetails`.
- Tab screens rely on the native tab bar's automatic content insets (no manual top inset, no absolute footers), so content never sits under the tab bar.
- Recipe photos: 26 licensed Wikimedia Commons photos bundled in `mobile/assets/recipes`, mapped by slug in `src/media/recipePhotos.ts` with attribution shown on the recipe screen. Recipes without a faithful photo use a quiet fallback; a photo of a different dish is never shown.
- New screens: «План харчування» (week navigation, generate / fill, long-press to remove), «Покупки на тиждень», «Аналітика ML», the «Додати до плану» modal; on the recipe screen «Чим замінити» and a «Схожі рецепти» carousel.
- Accessibility: roles, labels, checked and expanded states, live regions for errors and loading.
- Every data screen has loading, empty and error states. Pull-to-refresh, optimistic deletes and toggles, cache invalidation by dependency (pantry or diet change → recipes and featured).
- Token security: the refresh token sits in the Keychain (`AFTER_FIRST_UNLOCK`). The access token stays only in memory. Refresh is single-flight. On a rejected refresh the session resets and `Stack.Protected` routes the user back to sign-in.


## 11. Own machine-learning models (`recommendations/ml/`)

```
query ──► rule parser ─────────────┐ union (restrictions can only be ADDED)
      └─► ML query classifier ─────┘──► constraints ──► candidates (PostgreSQL)
                                                          │
                                     catalog/dietary.py ◄─┘ HARD FILTER (never ML)
                                                          │
                       availability + explainable score S │
                                                          ▼
           features(S components, request, pantry, user history) ──► GBRT ranker ──► rank, contributions
                                                          │                              │
                       final = (1−β)·S + β·100·(1 − (rank−1)/n),  β = 0.5    Ukrainian explanation templates
```

Everything runs on the backend CPU with scikit-learn; no external API is called. Models are trained by
`python manage.py train_models` and stored in one versioned file.

### 11.1 Query understanding

| Part | Method |
|---|---|
| Meal category (7 labels), dietary intents (10), preferences (7) | shared TF-IDF = character n-grams 2–5 (`char_wb`, robust to inflection and typos) ⊕ word 1–2-grams, then three **one-vs-rest logistic regression** heads (multi-label, `class_weight=balanced`, C = 8); label if p ≥ 0.5 |
| Time limit, servings | deterministic extraction (`ml/extract.py`): digits, number words («двадцять пʼять хвилин», «на трьох», «нас шестеро»), idioms («півгодини», «півтори години») |
| Ingredients | catalog n-gram resolver (unchanged, section 7) |

The ML parse is merged with the rule parser by **union** for restrictions and **minimum** for the time limit, so the
classifier can make the search stricter but can never remove a constraint.

**Dataset** (`ml/data/`): 159 hand-written, hand-labelled Ukrainian queries (`intent_handwritten.jsonl`) + 2 400
queries (6 000 in the full run) from a seeded template grammar (`ml/dataset.py`): paraphrase lexicons per label, openers, neutral ingredient
fillers, «без цибулі»-type distractors that must not become diets, time/servings phrases, noise (typos, casing,
apostrophes). Split: 80 % of the augmented queries + 50 % of the hand-written ones for training (4 880 in the full run); tests =
remaining 1 200 augmented and **79 unseen hand-written** queries. 5-fold CV chose character n-grams (2,4) for all groups and
C = 4 (categories) / 32 (diets, preferences); CV micro-F1 0.996–0.998. The generated splits are written to `ml/data/generated/`.

**Results** (full run, seed 42; micro-F1, hand-written test set, n = 79):

| Group | Rule parser | ML classifier | Rules ∪ ML (used in the app) |
|---|---|---|---|
| Meal category | 0.891 | 0.969 | **0.977** |
| Dietary intents | 0.806 | **0.989** | **0.989** |
| Preferences | 0.767 | **0.896** | **0.896** |
| Time limit (accuracy) | 1.000 | 1.000 | — |
| Servings (accuracy) | 0.924 | **1.000** | — |

On the augmented test set (n = 480) the classifier reaches 0.996–0.997 micro-F1 against 0.56–0.61 for the rules; that set
comes from the same grammar as the training data, so the hand-written set is the honest estimate. Most rule-parser misses
are paraphrases («щось на ранок», «рослинне», «пісне», «на скору руку», «щоб наїстися», «лактоза мені шкодить»).

### 11.2 Learning to rank

**Features** (`ml/features.py`, the same function at training and request time): S/100 and its gap to the best S in the
request (`det_gap`), relevance R, share of requested ingredients, category match, share of satisfied wishes, pantry
coverage, number of items to buy, time / limit, total time, difficulty, expiring items used, favourite, times cooked,
dismissed, **category affinity** (share of the user's favourites/cooked in this category minus dismissed), **ingredient
affinity** (cosine between the recipe's core ingredients and the user's taste vector: +2 favourite, +1 per cook ≤ 3,
−1.5 dismissed; spices, oils and water excluded), history size. `−1` encodes "not applicable".

**Synthetic interaction dataset** (`ml/simulation.py`, documented assumptions): no real usage log exists, so 200 users are
simulated over the real catalog, and every candidate is evaluated by the production code (hard filter → availability →
score). Each user has a hidden taste (category preference ~ N(0, 0.8), 4 loved / 3 disliked ingredients); their history
is sampled from what they like (favourite/cooked) plus random dismissals of disliked dishes; 25 % have a diet
restriction and some have no history (cold start). Each of 4 sessions has a random pantry (15 % empty, some items expiring)
and a random request. Hidden utility:

$$U = base(r) + 2.2\,req + 1.0\,cat + 0.7\,pref + 1.3\alpha\,cov - 1.5\lambda\max(0, t/L-1) + 0.35\,exp + \varepsilon,\quad \varepsilon\sim N(0,0.45)$$

Graded feedback by utility rank within the session: 3 = cooked, 2 = saved (next 2), 1 = opened (next 3), 0 = ignored.
Full run: 400 users → 1 524 sessions, 28 982 (user, recipe) rows (`ml/data/generated/ranking_interactions.csv`). Users are
split 80/20 (320 train, 80 test users) so no test user is seen in training.

**Models**: pointwise LTR with **gradient-boosted regression trees** (hyper-parameters from the grouped CV search, §11.2b;
full run: 300 trees, depth 3, learning rate 0.05, min leaf 80, subsample 0.8) — used in the app; ridge regression on the same features as a simpler learned baseline; the
deterministic score S as the baseline.

**Results on held-out simulated users** (full run, seed 42; graded NDCG with gain 2^g − 1, P@k counts grade ≥ 2, MRR of the "cooked" item):

| Test users | Model | NDCG@3 | NDCG@5 | P@3 | P@5 | MRR |
|---|---|---|---|---|---|---|
| All (302 sessions) | Baseline S | 0.507 | 0.565 | 0.449 | 0.362 | 0.473 |
| | Ridge | 0.572 | 0.624 | 0.511 | 0.395 | 0.515 |
| | **GBRT** | **0.596** | **0.644** | **0.526** | **0.408** | **0.540** |
| With history (226) | Baseline S | 0.505 | 0.566 | 0.444 | 0.364 | 0.476 |
| | **GBRT** | **0.629** | **0.671** | **0.557** | **0.422** | **0.575** |
| Cold start (76) | Baseline S | 0.513 | 0.560 | 0.465 | 0.355 | 0.465 |
| | GBRT | 0.495 | 0.564 | 0.434 | 0.366 | 0.438 |
| As in the app (top-8 by S re-ranked, β = 0.5) | Baseline S | 0.507 | 0.565 | 0.449 | 0.362 | 0.473 |
| | ML blend | 0.568 | 0.612 | 0.502 | 0.385 | 0.520 |

**Results on held-out real Food.com users** are printed by `train_models` and stored in the metrics file (`ranker.real`) once
the Kaggle files are in `ml_data/foodcom/`; they are not included here because the data was not available when this document
was written.

Interpretation: the learned model gains +8.9 NDCG@3 points overall and +12.4 for users with history; for cold-start users it
is on par with the baseline (slightly lower NDCG@3, equal NDCG@5), as expected, because the gain comes from the taste features. Most important features:
requested ingredients (0.25), `det_gap` (0.24), category affinity (0.15), ingredient affinity (0.07), S (0.06). The numbers
measure how well the model recovers the *simulated* preferences; with real usage logs the same command would be retrained on
real feedback.

### 11.2a Real users: Food.com

`ml/foodcom.py` reads the Food.com «Recipes and User Interactions» dataset (Majumder et al., EMNLP 2019; Kaggle
`shuyangli94/food-com-recipes-and-user-interactions`; 231 637 recipes, ~1.1 M ratings, 2000–2018) from
`backend/ml_data/foodcom/` (not redistributed; see README). Food.com has no requests or pantries, so it teaches the
**taste** part of ranking in the same feature space:

* recipe category from tags (`breakfast`, `soups-stews`, `salads`, `desserts`, `appetizers`/`snacks`, `side-dishes`, `main-dish`);
  ingredients as strings (affinity is a cosine, so no translation to the Ukrainian catalog is needed); time = `minutes`;
  difficulty from `n_steps`;
* per user (≥ 8 ratings, ratings of 0 = review without stars dropped), ordered by date: the first 80 % = history
  (5★ → favourite, 4★ → cooked, ≤ 2★ → dismissed), each of the next ratings (≤ 3) = one query: the recipe the user really rated
  next among 19 recipes the user never rated, sampled ∝ √popularity (harder than uniform negatives). Grades: 5★ → 3, 4★ → 2,
  1–3★ → 1, others 0;
* users are split 80/20; the popularity baseline counts ratings from the users' past only.

The final ranker is trained on simulated + real queries together. The report compares on held-out real users: random order,
popularity, a model trained on simulated data only, ridge, and the final GBRT.

### 11.2b Hyper-parameter search (full training run)

| Model | Search | Validation |
|---|---|---|
| Query classifier (per label group) | C ∈ {1, 2, 4, 8, 16, 32} × character n-grams ∈ {(2,4), (2,5), (1,6)} = 18 configs | 5-fold CV on the training queries, micro-F1 |
| Ranker (GBRT) | trees ∈ {300, 600} × depth ∈ {3, 5} × learning rate ∈ {0.05, 0.1} × min leaf ∈ {20, 80} = 16 configs | GroupKFold(4) **by user** on ≤ 3 000 training queries, mean NDCG@5 |

The (config × fold) fits run in parallel on all CPU cores (`--jobs`). The best configuration is refitted on the whole training
set; test users and the hand-written test queries are never used for tuning. `--quick` skips the searches (used by the tests).

### 11.3 Explanations from feature contributions

For a tree ensemble the prediction decomposes exactly: walking each tree from root to leaf, the change of the node value at
each split is credited to the split feature (Saabas attribution), so `f(x) = bias + Σ_j c_j(x)` (asserted to 1e-9 in
`test_ml.py`). `ml/explain.py` takes the two largest positive contributions and the largest negative one and renders fixed
Ukrainian templates filled with deterministic facts: «ML-модель обрала, бо містить продукти з вашого запиту: куряче філе і
усі потрібні продукти вже є. Мінус: готується довше за 30 хв.» The top contributions are also returned as `ml_factors` and
shown under «Деталі оцінювання». Templates never mention safety. For ML-ranked results the pipeline also adds an adaptation
tip when a missing ingredient can be replaced by a diet-safe substitute that is already in the pantry.

### 11.4 Training, artifacts and fallback

```bash
cd backend
.venv/bin/python manage.py train_models            # full: CV searches, ~5 min on an 8-core laptop (intent 88 s, ranker 201 s)
.venv/bin/python manage.py train_models --quick    # fixed hyper-parameters, ~10 s
.venv/bin/python manage.py train_models --seed 7 --users 600 --foodcom-users 15000 --jobs 4
```

Outputs: `ml_artifacts/smartrecipe_ml_v2.joblib` (both models + metadata + metrics, written atomically),
`ml_artifacts/smartrecipe_ml_v2.metrics.json` (everything in the tables above, per-label F1, top n-grams per diet), and the
generated datasets. The same seed and catalog give the same metrics and the same `model_id`
(`smartrecipe-ml-v2-<hash of metrics>`).

At runtime the bundle is loaded once and cached by file modification time. It is refused when the file is missing,
unreadable, has another schema version or feature list, or was trained with a different scikit-learn major.minor. In every
such case — and on any exception inside the model — the provider raises a typed error and the pipeline returns the
deterministic ranking with `llm.status = not_configured` / `model_error` and a Ukrainian message. The safety layer does not
depend on the model at all.

### 11.5 Safety boundary

ML decides only *order*, *wording* and *extra* constraints. It never decides allergen compatibility: candidates are hard-filtered
by `catalog/dietary.py` before ranking, the ranker can only reorder ids it was given, generated recipes are not produced by the
local provider, and every substitute, similar recipe and planned meal is checked by `dietary.evaluate` again.

## 12. New features

**Similar recipes** (`ml/similarity.py`). Each recipe → tokens: ingredient ids (water excluded), tags, category, name words.
TF-IDF (sub-linear tf) down-weights ubiquitous items such as salt and oil; similarity = cosine. Only recipes visible to the user
are compared; results that the user's restrictions block are skipped. The response includes the shared ingredients.

**Ingredient substitutions** (`catalog/substitutions.py`). A curated table of 67 pairs with a ratio and a cooking note
(e.g. milk → oat milk 1:1, butter → sunflower oil ×0.8, eggs → ½ banana). A substitute is shown only if
`dietary.evaluate([substitute], profile)` is `compatible` (or `no_restrictions`): no violation **and** no uncertainty, so
«may contain» items (e.g. oat milk for gluten-free users) and user-excluded ingredients are never offered. Ingredients that
break the profile are flagged «потрібна заміна» and listed first; substitutes already in the pantry are listed first.

**Weekly meal planner** (`apps/planner`). One recipe per (day, meal slot). Manual planning is refused for recipes that violate the
restrictions; if restrictions change later, affected entries are marked `conflict`. Generation fills empty slots: eligible recipes
of the slot's categories are ordered by the ML ranker (or by S without a model), the least-used recipe is chosen and a dish is never
repeated on consecutive days. The combined shopping list scales each recipe to the planned servings, sums quantities per ingredient
with the safe unit conversions of section 4 (unconvertible amounts are listed separately, never guessed), subtracts the pantry and
can be merged into the persistent shopping list.

**«Аналітика ML» screen** (mobile, from Profile) shows the model version and the tables above from `ml-metrics/`.
