export type Unit = 'g' | 'kg' | 'ml' | 'l' | 'pcs';
export type DietStatus = 'compatible' | 'unverified' | 'incompatible' | 'no_restrictions';
export type Category = 'breakfast' | 'main' | 'soup' | 'salad' | 'side' | 'snack' | 'dessert';

export interface User {
  id: number;
  email: string;
  name: string;
  preferred_cooking_time: number | null;
  default_servings: number;
  date_joined: string;
}

export interface AuthResponse {
  user: User;
  access: string;
  refresh: string;
}

export interface Paginated<T> {
  count: number;
  next: number | string | null;
  previous: number | string | null;
  results: T[];
}

export interface Ingredient {
  id: number;
  name: string;
  category: string;
  category_label: string;
  default_unit: Unit;
  default_unit_label: string;
  animal_origin: string;
  allergens: { code: string; label: string; presence: 'contains' | 'may_contain' }[];
  allergen_info_verified: boolean;
  aliases: string[];
  supported_units: Unit[];
}

export interface IngredientBrief {
  id: number;
  name: string;
  category: string;
  category_label: string;
}

export interface PantryItem {
  id: number;
  ingredient: IngredientBrief;
  quantity: number;
  unit: Unit;
  unit_label: string;
  display: string;
  expires_at: string | null;
  days_to_expiry: number | null;
  note: string;
  created_at: string;
  updated_at: string;
  merged?: boolean;
}

export interface PantryStats {
  total: number;
  categories: { label: string; count: number }[];
  expiring_soon: PantryItem[];
  expired_count: number;
}

export interface Restriction {
  id: number;
  code: string;
  name: string;
  kind: 'diet' | 'intolerance' | 'allergy';
  kind_label: string;
  description: string;
}

export interface Exclusion {
  id: number;
  ingredient: { id: number; name: string };
  reason: 'allergy' | 'dislike';
  reason_label: string;
}

/** `known: false` → the pantry is empty, so have/missing/coverage are unknown (null) — never show them as facts. */
export interface AvailabilitySummary {
  known: boolean;
  required: number;
  have: number | null;
  missing_count: number | null;
  coverage: number | null;
  basic_count: number;
}

export interface RecipeCard {
  id: number;
  slug: string;
  name: string;
  description: string;
  category: Category;
  category_label: string;
  difficulty: string;
  total_time: number;
  servings: number;
  image_url: string | null;
  tags: string[];
  provenance: string;
  is_verified: boolean;
  is_favorite: boolean;
  diet: { status: DietStatus; label: string };
  availability: AvailabilitySummary;
  score: number;
}

export interface IngredientLine {
  ingredient_id: number | null;
  name: string;
  quantity: number | null;
  unit: Unit | null;
  unit_label: string;
  display: string;
  note: string;
  is_optional: boolean;
  status: 'available' | 'partial' | 'missing' | 'unknown_quantity' | 'assumed' | 'declared';
  coverage: number;
  available_quantity: number | null;
  missing_quantity: number | null;
  expiring_soon: boolean;
}

export interface DietIssue {
  ingredient: string;
  restriction: string;
  severity: 'violation' | 'uncertain';
  is_allergy: boolean;
  message: string;
}

export interface ScoreComponent {
  key: 'relevance' | 'availability' | 'time' | 'history' | 'freshness';
  label: string;
  applicable: boolean;
  value: number;
  weight: number;
  contribution: number;
  explanation: string;
}

export type RankingSource = 'ml' | 'llm' | 'demo' | 'algorithm';

/** One feature contribution of the local ML ranker (exact decomposition of the model score). */
export interface MLFactor {
  feature: string;
  label: string;
  contribution: number;
}

export interface RecommendationItem {
  key: string;
  source: 'catalog' | 'generated';
  recipe_id: number | null;
  slug: string | null;
  name: string;
  description: string;
  category: Category;
  category_label: string;
  difficulty: string;
  difficulty_label: string;
  prep_time: number | null;
  cook_time: number | null;
  total_time: number;
  servings: number;
  image_url: string | null;
  provenance: string;
  is_verified: boolean;
  ingredients: IngredientLine[];
  available_ingredients: string[];
  missing_ingredients: string[];
  basic_ingredients: string[];
  availability: AvailabilitySummary;
  matches_request: boolean | null;
  matched_request_ingredients: string[];
  /** Short user-facing explanation lines; exact maths lives in `score.components`. */
  highlights: string[];
  steps: string[];
  reason: string;
  reason_source: 'ml' | 'llm' | 'algorithm';
  ranking_source: RankingSource;
  adaptation_tips: string | null;
  diet: { status: DietStatus; label: string; is_safe_for_allergies: boolean; issues: DietIssue[] };
  score: { final: number; deterministic: number; llm_rank: number | null; model?: number | null; components: ScoreComponent[] };
  /** Present when the local ML model ranked the result. */
  ml_factors?: MLFactor[];
  warnings: string[];
}

export interface RecipeDetail extends RecommendationItem {
  id: number;
  base_servings: number;
  is_favorite: boolean;
  tags: string[];
  nutrition: Record<string, number> | null;
  nutrition_verified: boolean;
  source_name: string;
  source_url: string | null;
  created_at: string;
}

export type LLMStatus =
  | 'ok' | 'demo' | 'disabled' | 'not_configured' | 'timeout' | 'provider_error' | 'auth_error' | 'invalid_output' | 'model_error' | 'error';

export interface RecommendationResponse {
  request_id?: number;
  query: string;
  mode: 'auto' | 'deterministic';
  ranking: { source: RankingSource; label: string };
  pantry: { is_empty: boolean; item_count: number; declared_available: string[]; message: string | null };
  relevance: { requested_ingredients: string[]; unrelated_hidden: number; no_direct_match: boolean };
  llm: { status: LLMStatus; provider: string | null; model: string | null; cached: boolean; message: string | null };
  constraints: {
    max_time: number | null;
    categories: string[];
    include_ingredients: string[];
    declared_available: string[];
    exclude_ingredients: string[];
    query_restrictions: string[];
    profile_restrictions: string[];
    preferences: string[];
    servings: number | null;
    unresolved_ingredients: string[];
    has_allergies: boolean;
  };
  results: RecommendationItem[];
  excluded: { count: number; examples: { name: string; reason: string }[] };
  summary: string | null;
  warnings: string[];
  duration_ms: number;
}

export interface RecommendationHistoryItem {
  id: number;
  query_text: string;
  mode: string;
  llm_status: LLMStatus;
  result_count: number;
  duration_ms: number;
  created_at: string;
  top_results: string[];
}

export interface ShoppingItem {
  id: number;
  ingredient: IngredientBrief | null;
  name: string;
  quantity: number | null;
  unit: Unit | null;
  display: string;
  is_purchased: boolean;
  source_label: string;
  merged?: boolean;
}

export interface CategoryCount {
  code: Category;
  label: string;
  count: number;
}

export interface LLMConfigStatus {
  status: 'ready' | 'not_configured' | 'demo' | 'disabled';
  provider: string | null;
  model: string | null;
  message: string;
}

/* ------------------------------------------------------------------ similar recipes & substitutions */
export interface SimilarRecipe extends RecipeCard {
  similarity: number;
  shared_ingredients: string[];
}

export interface Substitute {
  ingredient_id: number;
  name: string;
  ratio: number;
  note: string;
  in_pantry: boolean;
  diet_status: DietStatus;
}

export interface SubstitutionItem {
  ingredient_id: number;
  name: string;
  is_optional: boolean;
  /** The ingredient violates the user's restrictions. */
  needs_replacement: boolean;
  reason: string | null;
  in_pantry: boolean;
  substitutes: Substitute[];
  no_safe_substitute: boolean;
}

/* ------------------------------------------------------------------ meal planner */
export type MealSlot = 'breakfast' | 'lunch' | 'dinner' | 'snack';

export interface MealPlanEntry {
  id: number;
  date: string;
  meal: MealSlot;
  meal_label: string;
  servings: number;
  recipe: RecipeCard;
  /** The recipe no longer passes the user's (changed) restrictions. */
  conflict: boolean;
}

export interface MealPlanWeek {
  week_start: string;
  week_end: string;
  slots: { code: MealSlot; label: string }[];
  days: { date: string; weekday: string; meals: (MealPlanEntry | null)[] }[];
  entry_count: number;
  created?: number;
  skipped?: string[];
  ranking?: { source: 'ml' | 'algorithm'; label: string };
}

export interface PlanShoppingItem {
  ingredient_id: number | null;
  name: string;
  quantity: number | null;
  unit: Unit | null;
  display: string;
  in_pantry: number | null;
  to_buy: number | null;
  to_buy_display: string;
  to_taste: boolean;
  status: 'buy' | 'partial' | 'have' | 'check';
  recipes: string[];
}

export interface PlanShoppingList {
  week_start: string;
  week_end: string;
  recipe_count: number;
  to_buy_count: number;
  items: PlanShoppingItem[];
}

/* ------------------------------------------------------------------ ML analytics */
export interface RankingMetrics {
  'ndcg@3': number;
  'ndcg@5': number;
  'precision@3': number;
  'precision@5': number;
  mrr: number;
  queries: number;
}

export interface MLMetrics {
  available: boolean;
  reason?: string;
  message?: string;
  model_id?: string;
  created_at?: string;
  training_seconds?: number;
  intent?: {
    dataset: Record<string, number>;
    handwritten: { group: string; rules_f1: number; ml_f1: number; union_f1: number }[];
    augmented: { group: string; rules_f1: number; ml_f1: number; union_f1: number }[];
    time_accuracy: { rules: number; ml: number };
    servings_accuracy: { rules: number; ml: number };
  };
  ranker?: {
    dataset: Record<string, number>;
    subsets: Record<string, Record<string, RankingMetrics>>;
    feature_importances: { feature: string; label: string; importance: number }[];
    params?: Record<string, number>;
    tuning?: { best_params: Record<string, number>; 'best_cv_ndcg@5': number; configs: number; folds: number; sessions: number } | null;
    real?: {
      source: { name: string; citation: string; url: string; ratings: number; recipes: number };
      train_users: number;
      test_users: number;
      test_sessions: number;
      results: Record<string, RankingMetrics>;
    } | null;
  };
  mode?: 'quick' | 'full';
  stages_seconds?: Record<string, number>;
  intent_tuning?: Record<string, { best_params: Record<string, number | number[]>; best_cv_f1: number; configs: number; folds: number }>;
}
