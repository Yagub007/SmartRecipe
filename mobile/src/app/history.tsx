import { router } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useRecommendationById, useRecommendationHistory } from '@/api/hooks';
import type { RecommendationHistoryItem } from '@/api/types';
import { ListGroup, ListRow } from '@/components/List';
import { RecommendationResult } from '@/components/RecommendationResult';
import { Screen } from '@/components/Screen';
import { EmptyState, ErrorState, LoadingState } from '@/components/States';
import { Text } from '@/components/Text';
import { putGenerated } from '@/store/generatedRecipes';
import { spacing } from '@/theme';

const SOURCE: Record<string, string> = { ok: 'ШІ', demo: 'Демо', disabled: 'Алгоритм' };
const sourceLabel = (h: RecommendationHistoryItem) => SOURCE[h.llm_status] ?? 'Алгоритм (ШІ недоступний)';

export default function History() {
  const history = useRecommendationHistory();
  const [openId, setOpenId] = useState<number | null>(null);
  const detail = useRecommendationById(openId);

  return (
    <Screen refreshing={history.isRefetching} onRefresh={() => history.refetch()} gap={spacing.xl}>
      {history.isLoading ? (
        <LoadingState />
      ) : history.isError ? (
        <ErrorState message={errorMessage(history.error)} onRetry={() => history.refetch()} />
      ) : !history.data?.results.length ? (
        <EmptyState icon={{ ios: 'clock', android: 'schedule' }} title="Історія порожня" message="Тут зʼявлятимуться ваші запити на підбір рецептів." />
      ) : (
        history.data.results.map((h) => (
          <View key={h.id} style={{ gap: spacing.lg }}>
            <ListGroup>
              <ListRow key="row" title={h.query_text || 'Що приготувати зараз?'}
                subtitle={`${new Date(h.created_at).toLocaleString('uk-UA', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })} · ${sourceLabel(h)}\n${h.top_results.length ? h.top_results.join(' · ') : 'Без результатів'}`}
                accessory="chevron" onPress={() => setOpenId(openId === h.id ? null : h.id)} />
            </ListGroup>
            {openId === h.id ? (
              detail.isLoading ? <LoadingState /> : detail.data?.results.map((item, i) => (
                <RecommendationResult key={item.key} item={item} index={i}
                  pantryKnown={detail.data?.pantry ? !detail.data.pantry.is_empty : true}
                  onPress={() => item.recipe_id ? router.push(`/recipe/${item.recipe_id}`) : router.push(`/generated/${putGenerated(item, h.id)}`)} />
              ))
            ) : null}
          </View>
        ))
      )}
      {history.data?.results.length ? <Text variant="footnote" tone="tertiary" style={{ textAlign: 'center' }}>Оцінки збережено на момент запиту.</Text> : null}
    </Screen>
  );
}
