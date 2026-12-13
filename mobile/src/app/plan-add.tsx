import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Alert, View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useAddToMealPlan } from '@/api/hooks';
import type { MealSlot } from '@/api/types';
import { Button } from '@/components/Button';
import { Pill, PillRow, Segmented } from '@/components/Pill';
import { Screen } from '@/components/Screen';
import { Text } from '@/components/Text';
import { haptic } from '@/components/Touchable';
import { spacing } from '@/theme';
import { addDays, MEAL_SLOTS, mondayOf, shortDate, toIso, WEEKDAYS_SHORT } from '@/utils/week';

const SERVINGS = [1, 2, 3, 4, 6].map((n) => ({ value: n, label: String(n) }));

/** Modal: put a recipe into a day / meal slot of the weekly plan. */
export default function PlanAdd() {
  const { recipeId, name } = useLocalSearchParams<{ recipeId: string; name?: string }>();
  const today = toIso(new Date());
  const [week, setWeek] = useState(mondayOf());
  const [day, setDay] = useState(today);
  const [meal, setMeal] = useState<MealSlot>('dinner');
  const [servings, setServings] = useState(2);
  const add = useAddToMealPlan();
  const days = Array.from({ length: 7 }, (_, i) => addDays(week, i));

  const submit = () =>
    add.mutate({ date: day, meal, recipe_id: Number(recipeId), servings }, {
      onSuccess: () => { haptic('success'); router.back(); },
      onError: (e) => Alert.alert('Не вдалося додати', errorMessage(e)),
    });

  return (
    <Screen gap={spacing.xl}>
      {name ? <Text variant="title3">{name}</Text> : null}
      <View style={{ gap: spacing.sm }}>
        <Text variant="overline">Тиждень</Text>
        <Segmented label="Тиждень" value={week} onChange={(w) => { setWeek(w); setDay(w === mondayOf() ? today : w); }}
          options={[{ value: mondayOf(), label: 'Цей' }, { value: addDays(mondayOf(), 7), label: 'Наступний' }]} />
      </View>
      <View style={{ gap: spacing.sm }}>
        <Text variant="overline">День</Text>
        <PillRow>
          {days.map((d, i) => (
            <Pill key={d} label={`${WEEKDAYS_SHORT[i]} ${shortDate(d)}`} selected={day === d} onPress={() => setDay(d)} />
          ))}
        </PillRow>
      </View>
      <View style={{ gap: spacing.sm }}>
        <Text variant="overline">Прийом їжі</Text>
        <Segmented label="Прийом їжі" value={meal} onChange={(m) => setMeal(m as MealSlot)}
          options={MEAL_SLOTS.map((s) => ({ value: s.value, label: s.label }))} />
      </View>
      <View style={{ gap: spacing.sm }}>
        <Text variant="overline">Порцій</Text>
        <Segmented label="Порцій" value={servings} onChange={setServings} options={SERVINGS} />
      </View>
      <Text variant="footnote" tone="secondary">Якщо цей прийом їжі вже заплановано, рецепт буде замінено. Рецепти, що не відповідають вашим обмеженням, додати не можна.</Text>
      <Button title="Додати до плану" size="lg" loading={add.isPending} onPress={submit} icon={{ ios: 'calendar.badge.plus', android: 'event' }} />
    </Screen>
  );
}
