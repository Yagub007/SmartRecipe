# SmartRecipe

**Development of a Cross-Platform Intelligent Recipe Recommendation System Based on Available Ingredients and Dietary Restrictions** (university coursework).

SmartRecipe is an iOS-first mobile app (Expo / React Native, also runs on Android) with a Django REST backend. Users keep a virtual kitchen inventory, set dietary restrictions and allergies, and ask for recipes in Ukrainian ("Хочу щось ситне на вечерю без молочних продуктів, до 30 хвилин"). SmartRecipe's **own machine-learning models** (trained in Python with scikit-learn, no paid API) understand the request, rank the recipes with the user's history and explain the order. A **deterministic validation layer** has the final say on allergens, dietary rules and ingredient availability. Also: similar recipes, diet-safe ingredient substitutions and a weekly meal planner with a combined shopping list. OpenAI remains an optional provider.

```
SmartRecipe/
├── backend/   Django 5.2 + DRF + PostgreSQL + JWT + own ML models (scikit-learn) + optional LLM (pytest)
├── mobile/    Expo SDK 58, Expo Router, TanStack Query, RHF + Zod, SecureStore
└── docs/      ARCHITECTURE.md: architecture, data model, algorithm, formulas, tests
```

See **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** for the technical write-up.

---

## Requirements (macOS)

| Tool | Version |
|---|---|
| Python | 3.12+ (tested with 3.14) |
| PostgreSQL | 14+ (local install **or** Docker) |
| Node.js | **22.13+**. React Native 0.88 requires it. Node 20 gives engine warnings and can crash the web dev server. |
| iPhone | Expo Go app for SDK 58, on the same Wi-Fi as the Mac |

## 1. Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env            # then edit DATABASE_URL
```

Database: use **either** Docker…

```bash
docker compose up -d            # PostgreSQL on localhost:5433 (matches .env.example)
```

…**or** a local PostgreSQL:

```bash
createdb smartrecipe            # and set DATABASE_URL=postgres://<you>@localhost:5432/smartrecipe
```

Migrate, seed the curated catalog (63 ingredients, 11 restrictions, 31 recipes, 67 substitutions), train the models, then run the server on all interfaces so the phone can reach it:

```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_data --demo-user      # demo@smartrecipe.local / SmartRecipe2026!
.venv/bin/python manage.py train_models               # own ML models (a few minutes), prints the evaluation tables
.venv/bin/python manage.py runserver 0.0.0.0:8000
```

Optional: `.venv/bin/python manage.py createsuperuser`, then open the admin at http://localhost:8000/admin/.

### Tests

```bash
cd backend && .venv/bin/pytest          # 222 tests; trains its own small model, the LLM is always mocked, no API key needed
```

## 2. Mobile app (iOS)

```bash
cd mobile
npm install
cp .env.example .env
# Put your Mac's LAN IP in .env (find it with: ipconfig getifaddr en0)
#   EXPO_PUBLIC_API_URL=http://192.168.0.101:8000/api
npx expo start
```

Scan the QR code with the iPhone camera to open the app in Expo Go. The phone and the Mac must be on the same Wi-Fi. If `EXPO_PUBLIC_API_URL` is not set, development builds fall back to the Metro host's LAN IP on port 8000 and log a warning. The app never uses a hardcoded `localhost`.

Checks:

```bash
npx tsc --noEmit
npx eslint src
```

## Environment variables you must set

**backend/.env**

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `DJANGO_SECRET_KEY` | Long random string (required in production) |
| `LLM_PROVIDER` | `local` (default: own ML models, offline) · `openai` (optional) · `mock` (offline demo, labelled "Демо-режим") · `none` (deterministic only) |
| `ML_MODEL_PATH` | Model file. Default `ml_artifacts/smartrecipe_ml_v2.joblib` (written by `train_models`). |
| `ML_RANK_BLEND` | Weight of the ML ranking in the final score, default `0.5` (the deterministic score keeps the rest). |
| `ML_INTENT_THRESHOLD` | Probability threshold of the query classifier, default `0.5`. |
| `ML_DATA_DIR` | Third-party training data folder, default `backend/ml_data` (Food.com files in `foodcom/`). |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Only for `LLM_PROVIDER=openai`. |
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev` locally, `config.settings.prod` in production |

Optional: `OPENAI_BASE_URL`, `LLM_TIMEOUT_SECONDS` (25), `LLM_MAX_RETRIES` (2), `LLM_CACHE_TTL_SECONDS` (3600), `JWT_ACCESS_MINUTES`, `JWT_REFRESH_DAYS`, `THROTTLE_RECOMMENDATIONS` (`30/hour`).

**mobile/.env**

| Variable | Purpose |
|---|---|
| `EXPO_PUBLIC_API_URL` | Public backend address reachable from the phone, e.g. `http://192.168.0.101:8000/api` |

The LLM key lives only in the backend environment. The mobile app never receives it.

## Own ML models

`LLM_PROVIDER=local` is the default. Train (or retrain after changing the catalog):

```bash
cd backend
.venv/bin/python manage.py train_models                 # seed 42; --seed, --users, --sessions, --augmented, --output
```

### Real training data (Food.com, optional but recommended)

The ranker can learn from **real users**: the Food.com «Recipes and User Interactions» dataset
(Majumder et al., EMNLP 2019 — 231 637 recipes, ~1.1 M ratings). It is not redistributed with the project; download it with your
Kaggle account from https://www.kaggle.com/datasets/shuyangli94/food-com-recipes-and-user-interactions and put the two files here:

```
backend/ml_data/foodcom/RAW_recipes.csv
backend/ml_data/foodcom/RAW_interactions.csv
```

(`ml_data/` is git-ignored.) `train_models` picks them up automatically and adds a «real users» evaluation (random, popularity,
model trained without real data, final model). Without the files the ranker is trained on the simulated dataset only.

Training modes:

```bash
.venv/bin/python manage.py train_models            # full: CV grid searches, 6 000 queries, 400 simulated + up to 6 000 real users (minutes)
.venv/bin/python manage.py train_models --quick    # fixed hyper-parameters, small data (seconds)
.venv/bin/python manage.py train_models --foodcom-users 15000 --jobs 4   # more real users / fewer CPU workers
```

This trains the Ukrainian query classifier and the learning-to-rank model, compares them with the rule parser and the deterministic
score, prints the tables and writes `ml_artifacts/smartrecipe_ml_v2.joblib` + `.metrics.json` and the datasets in
`apps/recommendations/ml/data/generated/`. Check: `GET /api/recommendations/llm-status/` returns `"provider": "local", "status": "ready"`;
the metrics are at `GET /api/recommendations/ml-metrics/` and on the «Аналітика ML» screen (Профіль → Аналітика ML).

Without the model file (or with an incompatible one) everything still works with the deterministic algorithm, and the app says
«ML-моделі ще не натреновано». Details, datasets and results: [docs/ARCHITECTURE.md §11](docs/ARCHITECTURE.md).

Optional OpenAI: set `LLM_PROVIDER=openai` and `OPENAI_API_KEY=sk-...` in `backend/.env`, then restart `runserver`.

## Known limitations

- The seed catalog is deliberately small and curated (29 recipes). Allergen data is modelled on typical plain products. Processed products (bread, mayonnaise, soy sauce, pickles, tahini) are marked as having *incomplete* allergen data, so the app shows them as "не перевірено".
- 26 of 31 recipes have a bundled, licensed Wikimedia Commons photo (attribution on the recipe screen). The other 5 had no faithful photo and use a minimal fallback rather than a picture of another dish. `image_url` is still supported for new recipes.
- Nutrition values are not shown because none are verified (`nutrition_verified=False`).
- SmartRecipe has no real usage logs of its own. The ranker learns taste from real Food.com users (when the Kaggle files are present) and request/pantry trade-offs from a simulated dataset; Food.com is English and US-centric, so only language-independent features (category and ingredient affinity, time, difficulty, history) are transferred. The Ukrainian query classifier is trained on hand-written + generated queries, because no public Ukrainian dataset with these labels exists.
- The local ML provider does not generate new recipes; generation is only available with `LLM_PROVIDER=openai`.
- AI-generated ideas live in memory on the device until saved. Saving is refused when any ingredient could not be matched to the catalog.
- The web target is not supported: the Expo web dev server ran out of memory during server-side rendering on Node 20. iOS and Android are the targets.
- The recommendation response cache uses Django's local-memory cache (per process). Use Redis for multi-process production deployments.
