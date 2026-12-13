import { router, useLocalSearchParams } from 'expo-router';
import { Alert, View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useAddPlanToShopping, usePlanShoppingList } from '@/api/hooks';
import type { PlanShoppingItem } from '@/api/types';
import { Button } from '@/components/Button';
import { ListGroup, ListRow } from '@/components/List';
import { Screen } from '@/components/Screen';
import { EmptyState, ErrorState, LoadingState } from '@/components/States';
import { Text } from '@/components/Text';
import { haptic } from '@/components/Touchable';
import { spacing } from '@/theme';
import { mondayOf, shortDate } from '@/utils/week';

const GROUPS: { status: PlanShoppingItem['status'][]; header: string }[] = [
  { status: ['buy', 'partial'], header: 'Докупити' },
  { status: ['check'], header: 'Перевірте кількість' },
  { status: ['have'], header: 'Вже є вдома' },
];

/** Combined shopping list for the planned week: quantities summed across recipes, minus the pantry. */
export default function MealPlanShopping() {
  const { week = mondayOf() } = useLocalSearchParams<{ week?: string }>();
  const list = usePlanShoppingList(week);
  const add = useAddPlanToShopping();
  const data = list.data;

  return (
    <Screen refreshing={list.isRefetching} onRefresh={() => list.refetch()} gap={spacing.xl}
      footer={data?.to_buy_count ? (
        <Button title={`Додати до списку покупок (${data.to_buy_count})`} loading={add.isPending}
          icon={{ ios: 'cart.badge.plus', android: 'add_shopping_cart' }}
          onPress={() => add.mutate(week, {
            onSuccess: (r) => {
              haptic('success');
              Alert.alert('Додано до списку покупок', `Нових позицій: ${r.added}${r.merged ? `, оновлено: ${r.merged}` : ''}.`, [
                { text: 'Гаразд', style: 'cancel' },
                { text: 'Відкрити список', onPress: () => router.push('/shopping-list') },
              ]);
            },
            onError: (e) => Alert.alert('Помилка', errorMessage(e)),
          })} />
      ) : undefined}>
      {list.isLoading ? (
        <LoadingState />
      ) : list.isError || !data ? (
        <ErrorState message={errorMessage(list.error)} onRetry={() => list.refetch()} />
      ) : data.recipe_count === 0 ? (
        <EmptyState icon={{ ios: 'calendar', android: 'calendar_month' }} title="План порожній" message="Спершу додайте страви до плану на цей тиждень." />
      ) : (
        <>
          <Text variant="subhead" tone="secondary">
            Тиждень {shortDate(data.week_start)} – {shortDate(data.week_end)} · страв у плані: {data.recipe_count}. Кількості підсумовано з урахуванням порцій і того, що вже є на кухні.
          </Text>
          {GROUPS.map((g) => {
            const items = data.items.filter((i) => g.status.includes(i.status));
            if (!items.length) return null;
            return (
              <ListGroup key={g.header} header={`${g.header} · ${items.length}`}>
                {items.map((i) => (
                  <ListRow key={`${i.ingredient_id}-${i.name}`} title={i.name}
                    subtitle={[`усього: ${i.display}`, i.in_pantry != null ? `є: ${String(i.in_pantry).replace('.', ',')}` : null,
                      i.recipes.slice(0, 3).join(', ')].filter(Boolean).join(' · ')}
                    value={g.status.includes('have') ? undefined : i.to_buy_display.replace('.', ',')} />
                ))}
              </ListGroup>
            );
          })}
          <View />
        </>
      )}
    </Screen>
  );
}
