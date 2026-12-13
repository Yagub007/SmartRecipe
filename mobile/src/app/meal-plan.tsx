import { router } from 'expo-router';
import { useState } from 'react';
import { Alert, StyleSheet, View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useClearMealPlan, useDeleteMealPlanEntry, useGenerateMealPlan, useMealPlan } from '@/api/hooks';
import type { MealPlanEntry } from '@/api/types';
import { Button, IconButton } from '@/components/Button';
import { ListGroup, ListRow } from '@/components/List';
import { Screen } from '@/components/Screen';
import { ErrorState, LoadingState, Notice } from '@/components/States';
import { Text } from '@/components/Text';
import { haptic } from '@/components/Touchable';
import { spacing } from '@/theme';
import { formatMinutes } from '@/utils/format';
import { addDays, mondayOf, shortDate, toIso } from '@/utils/week';

const VISIBLE_SLOTS = ['breakfast', 'lunch', 'dinner'] as const;

export default function MealPlan() {
  const [week, setWeek] = useState(mondayOf());
  const plan = useMealPlan(week);
  const generate = useGenerateMealPlan();
  const remove = useDeleteMealPlanEntry();
  const clear = useClearMealPlan();
  const [notice, setNotice] = useState<string | null>(null);
  const today = toIso(new Date());
  const data = plan.data;

  const runGenerate = (replace: boolean) =>
    generate.mutate({ week, replace, meals: [...VISIBLE_SLOTS] }, {
      onSuccess: (r) => { haptic('success'); setNotice(`${r.ranking?.label ?? ''}${r.skipped?.length ? ` Не заповнено: ${r.skipped.length}.` : ''}`); },
      onError: (e) => Alert.alert('Не вдалося скласти план', errorMessage(e)),
    });

  const confirmRemove = (e: MealPlanEntry) => Alert.alert('Прибрати з плану?', `${e.meal_label}: ${e.recipe.name}`, [
    { text: 'Скасувати', style: 'cancel' },
    { text: 'Прибрати', style: 'destructive', onPress: () => remove.mutate(e.id, { onError: (err) => Alert.alert('Помилка', errorMessage(err)) }) },
  ]);

  return (
    <Screen refreshing={plan.isRefetching} onRefresh={() => plan.refetch()} gap={spacing.xl}>
      <View style={styles.weekNav}>
        <IconButton ios="chevron.left" android="chevron_left" label="Попередній тиждень" onPress={() => { setNotice(null); setWeek(addDays(week, -7)); }} />
        <View style={{ alignItems: 'center' }}>
          <Text variant="headline">{shortDate(week)} – {shortDate(addDays(week, 6))}</Text>
          <Text variant="footnote" tone="secondary">{week === mondayOf() ? 'Цей тиждень' : week > mondayOf() ? 'Наступні тижні' : 'Минулий тиждень'}</Text>
        </View>
        <IconButton ios="chevron.right" android="chevron_right" label="Наступний тиждень" onPress={() => { setNotice(null); setWeek(addDays(week, 7)); }} />
      </View>

      <View style={{ gap: spacing.sm }}>
        <Button title={data?.entry_count ? 'Заповнити порожні місця' : 'Скласти план на тиждень'} icon={{ ios: 'wand.and.stars', android: 'auto_awesome' }}
          loading={generate.isPending} onPress={() => runGenerate(false)} />
        {data?.entry_count ? (
          <View style={styles.row2}>
            <Button title="Список покупок" variant="secondary" style={{ flex: 1 }} icon={{ ios: 'cart', android: 'shopping_cart' }}
              onPress={() => router.push({ pathname: '/meal-plan-shopping', params: { week } })} />
            <Button title="Очистити" variant="plain" style={{ flex: 1 }} onPress={() => Alert.alert('Очистити тиждень?', undefined, [
              { text: 'Скасувати', style: 'cancel' },
              { text: 'Очистити', style: 'destructive', onPress: () => clear.mutate(week) },
            ])} />
          </View>
        ) : null}
        {notice ? <Notice text={notice} icon={{ ios: 'cpu', android: 'memory' }} /> : null}
      </View>

      {plan.isLoading ? (
        <LoadingState />
      ) : plan.isError || !data ? (
        <ErrorState message={errorMessage(plan.error)} onRetry={() => plan.refetch()} />
      ) : (
        data.days.map((day) => {
          const slots = data.slots.map((s, i) => ({ slot: s, entry: day.meals[i] }))
            .filter(({ slot, entry }) => entry || (VISIBLE_SLOTS as readonly string[]).includes(slot.code));
          return (
            <ListGroup key={day.date} header={`${day.weekday}, ${shortDate(day.date)}${day.date === today ? ' · сьогодні' : ''}`}>
              {slots.map(({ slot, entry }) => entry ? (
                <ListRow key={slot.code} title={entry.recipe.name}
                  subtitle={[slot.label, formatMinutes(entry.recipe.total_time), `${entry.servings} порц.`,
                    entry.conflict ? 'не відповідає вашим обмеженням' : null].filter(Boolean).join(' · ')}
                  icon={entry.conflict ? { ios: 'exclamationmark.triangle', android: 'warning_amber' } : undefined}
                  accessory="chevron" onPress={() => router.push(`/recipe/${entry.recipe.id}`)} onLongPress={() => confirmRemove(entry)}
                  accessibilityHint="Утримуйте, щоб прибрати з плану" />
              ) : (
                <ListRow key={slot.code} title={slot.label} titleTone="secondary" value="—" />
              ))}
            </ListGroup>
          );
        })
      )}
      <Text variant="footnote" tone="tertiary" style={{ textAlign: 'center' }}>
        Додавайте страви кнопкою «До плану» на сторінці рецепта. Утримуйте страву, щоб прибрати її.
      </Text>
    </Screen>
  );
}

const styles = StyleSheet.create({
  weekNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  row2: { flexDirection: 'row', gap: spacing.md },
});
