import type { RecommendationItem } from '@/api/types';

/** In-memory hand-off of AI-generated ideas (they have no catalog id) from results to the detail screen. */
const store = new Map<string, { item: RecommendationItem; requestId: number | null }>();

export function putGenerated(item: RecommendationItem, requestId: number | null): string {
  const id = `${requestId ?? 'x'}-${item.key}`;
  store.set(id, { item, requestId });
  return id;
}

export function getGenerated(id: string) {
  return store.get(id);
}
