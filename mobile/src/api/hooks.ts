import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api } from './client';
import type {
  CategoryCount,
  Exclusion,
  Ingredient,
  LLMConfigStatus,
  MealPlanWeek,
  MealSlot,
  MLMetrics,
  Paginated,
  PantryItem,
  PantryStats,
  RecipeCard,
  RecipeDetail,
  RecommendationHistoryItem,
  RecommendationItem,
  RecommendationResponse,
  Restriction,
  PlanShoppingList,
  ShoppingItem,
  SimilarRecipe,
  SubstitutionItem,
  Unit,
  User,
} from './types';

export const keys = {
  me: ['me'] as const,
  pantry: ['pantry'] as const,
  pantryStats: ['pantry', 'stats'] as const,
  ingredients: (q: string) => ['ingredients', q] as const,
  recipes: (params: object) => ['recipes', params] as const,
  recipe: (id: number, servings?: number) => ['recipe', id, servings ?? null] as const,
  categories: ['recipe-categories'] as const,
  favorites: (params: object) => ['favorites', params] as const,
  featured: ['featured'] as const,
  restrictions: ['restrictions'] as const,
  myRestrictions: ['my-restrictions'] as const,
  exclusions: ['exclusions'] as const,
  shopping: ['shopping-list'] as const,
  history: ['recommendation-history'] as const,
  llmStatus: ['llm-status'] as const,
  similar: (id: number) => ['recipe-similar', id] as const,
  substitutions: (id: number) => ['recipe-substitutions', id] as const,
  mealPlan: (week: string) => ['meal-plan', week] as const,
  planShopping: (week: string) => ['meal-plan', week, 'shopping'] as const,
  mlMetrics: ['ml-metrics'] as const,
};

/* ------------------------------------------------------------------ profile */
export const useMe = () => useQuery({ queryKey: keys.me, queryFn: () => api<User>('/users/me/') });

export function useUpdateMe() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<Pick<User, 'name' | 'preferred_cooking_time' | 'default_servings'>>) =>
      api<User>('/users/me/', { method: 'PATCH', body }),
    onSuccess: (user) => {
      qc.setQueryData(keys.me, user);
      qc.invalidateQueries({ queryKey: ['recipes'] });
      qc.invalidateQueries({ queryKey: keys.featured });
    },
  });
}

/* ------------------------------------------------------------------ restrictions */
export const useRestrictions = () =>
  useQuery({ queryKey: keys.restrictions, queryFn: () => api<Restriction[]>('/restrictions/'), staleTime: 60 * 60 * 1000 });

export const useMyRestrictions = () =>
  useQuery({ queryKey: keys.myRestrictions, queryFn: () => api<Restriction[]>('/users/restrictions/') });

function invalidateDietDependent(qc: ReturnType<typeof useQueryClient>) {
  qc.invalidateQueries({ queryKey: ['recipes'] });
  qc.invalidateQueries({ queryKey: ['recipe-similar'] });
  qc.invalidateQueries({ queryKey: ['recipe-substitutions'] });
  qc.invalidateQueries({ queryKey: ['meal-plan'] });
  qc.invalidateQueries({ queryKey: ['recipe'] });
  qc.invalidateQueries({ queryKey: ['favorites'] });
  qc.invalidateQueries({ queryKey: keys.featured });
}

export function useSetMyRestrictions() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (codes: string[]) => api<Restriction[]>('/users/restrictions/', { method: 'PUT', body: { codes } }),
    onSuccess: (data) => {
      qc.setQueryData(keys.myRestrictions, data);
      invalidateDietDependent(qc);
    },
  });
}

export const useExclusions = () => useQuery({ queryKey: keys.exclusions, queryFn: () => api<Exclusion[]>('/users/exclusions/') });

export function useAddExclusion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { ingredient_id: number; reason: 'allergy' | 'dislike' }) =>
      api<Exclusion>('/users/exclusions/', { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: keys.exclusions });
      invalidateDietDependent(qc);
    },
  });
}

export function useRemoveExclusion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api(`/users/exclusions/${id}/`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: keys.exclusions });
      invalidateDietDependent(qc);
    },
  });
}

/* ------------------------------------------------------------------ ingredients & pantry */
export const useIngredientSearch = (q: string) =>
  useQuery({
    queryKey: keys.ingredients(q),
    queryFn: () => api<Paginated<Ingredient>>('/ingredients/', { query: { search: q, page_size: 30 } }),
    placeholderData: keepPreviousData,
    staleTime: 5 * 60 * 1000,
  });

export const usePantry = () => useQuery({ queryKey: keys.pantry, queryFn: () => api<PantryItem[]>('/pantry/') });
export const usePantryStats = () => useQuery({ queryKey: keys.pantryStats, queryFn: () => api<PantryStats>('/pantry/stats/') });

function invalidatePantryDependent(qc: ReturnType<typeof useQueryClient>) {
  qc.invalidateQueries({ queryKey: keys.pantry });
  qc.invalidateQueries({ queryKey: ['recipe-substitutions'] });
  qc.invalidateQueries({ queryKey: ['meal-plan'] });
  qc.invalidateQueries({ queryKey: ['recipes'] });
  qc.invalidateQueries({ queryKey: ['recipe'] });
  qc.invalidateQueries({ queryKey: keys.featured });
}

export interface PantryInput {
  ingredient_id: number;
  quantity: number;
  unit: Unit;
  expires_at?: string | null;
  note?: string;
}

export function useAddPantryItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: PantryInput) => api<PantryItem>('/pantry/', { method: 'POST', body: { ...body } }),
    onSuccess: () => invalidatePantryDependent(qc),
  });
}

export function useUpdatePantryItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: Partial<PantryInput> & { id: number }) =>
      api<PantryItem>(`/pantry/${id}/`, { method: 'PATCH', body }),
    onSuccess: () => invalidatePantryDependent(qc),
  });
}

export function useDeletePantryItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api(`/pantry/${id}/`, { method: 'DELETE' }),
    onMutate: async (id) => {
      await qc.cancelQueries({ queryKey: keys.pantry });
      const prev = qc.getQueryData<PantryItem[]>(keys.pantry);
      qc.setQueryData<PantryItem[]>(keys.pantry, (old) => old?.filter((i) => i.id !== id));
      return { prev };
    },
    onError: (_e, _id, ctx) => ctx?.prev && qc.setQueryData(keys.pantry, ctx.prev),
    onSettled: () => invalidatePantryDependent(qc),
  });
}

/* ------------------------------------------------------------------ recipes */
export interface RecipeQuery {
  search?: string;
  category?: string;
  max_time?: number;
  compatible?: boolean;
  ordering?: 'score' | 'time' | 'name';
  page_size?: number;
}

export const useRecipes = (params: RecipeQuery) =>
  useQuery({
    queryKey: keys.recipes(params),
    queryFn: () =>
      api<Paginated<RecipeCard>>('/recipes/', {
        query: { ...params, compatible: params.compatible ? 1 : undefined } as Record<string, string | number | undefined>,
      }),
    placeholderData: keepPreviousData,
  });

export const useRecipe = (id: number, servings?: number) =>
  useQuery({
    queryKey: keys.recipe(id, servings),
    queryFn: () => api<RecipeDetail>(`/recipes/${id}/`, { query: { servings } }),
    placeholderData: keepPreviousData,
    enabled: Number.isFinite(id),
  });

export const useCategories = () =>
  useQuery({ queryKey: keys.categories, queryFn: () => api<CategoryCount[]>('/recipes/categories/'), staleTime: 10 * 60 * 1000 });

export const useFeatured = () =>
  useQuery({ queryKey: keys.featured, queryFn: () => api<{ results: RecommendationItem[]; excluded_count: number }>('/recommendations/featured/') });

export function useRecipeInteraction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, kind }: { id: number; kind: 'cooked' | 'dismiss' }) =>
      api(`/recipes/${id}/interactions/`, { method: 'POST', body: { kind } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.featured }),
  });
}

/* ------------------------------------------------------------------ favourites */
export const useFavorites = (params: { search?: string; category?: string }) =>
  useQuery({
    queryKey: keys.favorites(params),
    queryFn: () => api<{ count: number; results: RecipeCard[] }>('/favorites/', { query: params }),
    placeholderData: keepPreviousData,
  });

export function useToggleFavorite() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, favorite }: { id: number; favorite: boolean }) =>
      favorite ? api('/favorites/', { method: 'POST', body: { recipe_id: id } }) : api(`/favorites/${id}/`, { method: 'DELETE' }),
    onMutate: async ({ id, favorite }) => {
      const prefix = ['recipe', id];
      await qc.cancelQueries({ queryKey: prefix });
      qc.setQueriesData<RecipeDetail>({ queryKey: prefix }, (old) => (old ? { ...old, is_favorite: favorite } : old));
    },
    onSettled: (_d, _e, { id }) => {
      qc.invalidateQueries({ queryKey: ['favorites'] });
      qc.invalidateQueries({ queryKey: ['recipe', id] });
      qc.invalidateQueries({ queryKey: ['recipes'] });
    },
  });
}

/* ------------------------------------------------------------------ recommendations */
export interface RecommendationInput {
  query: string;
  max_time?: number | null;
  category?: string | null;
  mode?: 'auto' | 'deterministic';
  allow_generation?: boolean;
  servings?: number | null;
}

export function useRecommend() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: RecommendationInput) =>
      api<RecommendationResponse>('/recommendations/', { method: 'POST', body: { ...body }, timeoutMs: 90000 }),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.history }),
  });
}

export const useLLMStatus = () =>
  useQuery({ queryKey: keys.llmStatus, queryFn: () => api<LLMConfigStatus>('/recommendations/llm-status/'), staleTime: 5 * 60 * 1000 });

export const useRecommendationHistory = () =>
  useQuery({
    queryKey: keys.history,
    queryFn: () => api<Paginated<RecommendationHistoryItem>>('/recommendations/history/'),
  });

export const useRecommendationById = (id: number | null) =>
  useQuery({
    queryKey: ['recommendation', id],
    queryFn: () => api<RecommendationResponse>(`/recommendations/${id}/`),
    enabled: id != null,
  });

export function useSaveGenerated() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ requestId, key }: { requestId: number; key: string }) =>
      api<{ recipe_id: number }>(`/recommendations/${requestId}/save-generated/`, { method: 'POST', body: { key } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['favorites'] }),
  });
}

/* ------------------------------------------------------------------ shopping list */
export const useShoppingList = () => useQuery({ queryKey: keys.shopping, queryFn: () => api<ShoppingItem[]>('/shopping-list/') });

export function useAddShoppingItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { ingredient_id?: number | null; name?: string; quantity?: number | null; unit?: Unit | null }) =>
      api<ShoppingItem>('/shopping-list/', { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.shopping }),
  });
}

export function useAddMissingToShopping() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { recipe_id: number; servings?: number } | { items: object[]; source_label: string }) =>
      api<{ added: number; merged: number }>('/shopping-list/from-recipe/', { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.shopping }),
  });
}

export function useUpdateShoppingItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: number; is_purchased?: boolean; quantity?: number | null; unit?: Unit | null }) =>
      api<ShoppingItem>(`/shopping-list/${id}/`, { method: 'PATCH', body }),
    onMutate: async ({ id, ...patch }) => {
      await qc.cancelQueries({ queryKey: keys.shopping });
      const prev = qc.getQueryData<ShoppingItem[]>(keys.shopping);
      qc.setQueryData<ShoppingItem[]>(keys.shopping, (old) => old?.map((i) => (i.id === id ? { ...i, ...patch } : i)));
      return { prev };
    },
    onError: (_e, _v, ctx) => ctx?.prev && qc.setQueryData(keys.shopping, ctx.prev),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.shopping }),
  });
}

export function useDeleteShoppingItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api(`/shopping-list/${id}/`, { method: 'DELETE' }),
    onMutate: async (id) => {
      await qc.cancelQueries({ queryKey: keys.shopping });
      const prev = qc.getQueryData<ShoppingItem[]>(keys.shopping);
      qc.setQueryData<ShoppingItem[]>(keys.shopping, (old) => old?.filter((i) => i.id !== id));
      return { prev };
    },
    onError: (_e, _v, ctx) => ctx?.prev && qc.setQueryData(keys.shopping, ctx.prev),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.shopping }),
  });
}

export function useShoppingBulk() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (action: 'clear-purchased' | 'move-to-pantry') =>
      api<{ deleted?: number; moved?: number; skipped?: string[] }>(`/shopping-list/${action}/`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: keys.shopping });
      invalidatePantryDependent(qc);
    },
  });
}

/* ------------------------------------------------------------------ similar recipes & substitutions */
export const useSimilarRecipes = (id: number) =>
  useQuery({
    queryKey: keys.similar(id),
    queryFn: () => api<{ method: string; results: SimilarRecipe[] }>(`/recipes/${id}/similar/`, { query: { limit: 6 } }),
    enabled: Number.isFinite(id),
  });

export const useRecipeSubstitutions = (id: number) =>
  useQuery({
    queryKey: keys.substitutions(id),
    queryFn: () => api<{ recipe_id: number; has_restrictions: boolean; items: SubstitutionItem[] }>(`/recipes/${id}/substitutions/`),
    enabled: Number.isFinite(id),
  });

/* ------------------------------------------------------------------ meal planner */
export const useMealPlan = (week: string) =>
  useQuery({ queryKey: keys.mealPlan(week), queryFn: () => api<MealPlanWeek>('/meal-plan/', { query: { week } }) });

export function useAddToMealPlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { date: string; meal: MealSlot; recipe_id: number; servings?: number }) =>
      api<{ id: number }>('/meal-plan/entries/', { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['meal-plan'] }),
  });
}

export function useUpdateMealPlanEntry() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: number; servings?: number; recipe_id?: number }) =>
      api(`/meal-plan/entries/${id}/`, { method: 'PATCH', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['meal-plan'] }),
  });
}

export function useDeleteMealPlanEntry() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api(`/meal-plan/entries/${id}/`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['meal-plan'] }),
  });
}

export function useGenerateMealPlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { week: string; meals?: MealSlot[]; servings?: number; replace?: boolean }) =>
      api<MealPlanWeek>('/meal-plan/generate/', { method: 'POST', body, timeoutMs: 60000 }),
    onSuccess: (data) => {
      qc.setQueryData(keys.mealPlan(data.week_start), data);
      qc.invalidateQueries({ queryKey: ['meal-plan'] });
    },
  });
}

export function useClearMealPlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (week: string) => api<{ deleted: number }>('/meal-plan/', { method: 'DELETE', query: { week } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['meal-plan'] }),
  });
}

export const usePlanShoppingList = (week: string) =>
  useQuery({ queryKey: keys.planShopping(week), queryFn: () => api<PlanShoppingList>('/meal-plan/shopping-list/', { query: { week } }) });

export function useAddPlanToShopping() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (week: string) =>
      api<{ added: number; merged: number }>('/meal-plan/shopping-list/', { method: 'POST', body: { week } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.shopping }),
  });
}

/* ------------------------------------------------------------------ ML analytics */
export const useMLMetrics = () =>
  useQuery({ queryKey: keys.mlMetrics, queryFn: () => api<MLMetrics>('/recommendations/ml-metrics/'), staleTime: 10 * 60 * 1000 });
