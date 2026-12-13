import { router, Stack, useLocalSearchParams } from 'expo-router';
import { Fragment, useState } from 'react';
import { View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useRecipes } from '@/api/hooks';
import { SearchField } from '@/components/Input';
import { ListGroup, ListRow } from '@/components/List';
import { Pill, PillRow, Segmented } from '@/components/Pill';
import { RecipeRow, RowSeparator } from '@/components/RecipeCards';
import { Screen } from '@/components/Screen';
import { EmptyState, ErrorState, LoadingState } from '@/components/States';
import { Text } from '@/components/Text';
import { spacing } from '@/theme';

const CATS = [
  { code: undefined, label: 'Усі' }, { code: 'breakfast', label: 'Сніданки' }, { code: 'main', label: 'Основні' },
  { code: 'soup', label: 'Супи' }, { code: 'salad', label: 'Салати' }, { code: 'side', label: 'Гарніри' },
  { code: 'snack', label: 'Закуски' }, { code: 'dessert', label: 'Десерти' },
] as const;
const TIMES: { value: number | null; label: string }[] = [
  { value: null, label: 'Будь-який' }, { value: 20, label: '20 хв' }, { value: 30, label: '30 хв' }, { value: 45, label: '45 хв' },
];

export default function Recipes() {
  const params = useLocalSearchParams<{ search?: string; category?: string; title?: string }>();
  const [search, setSearch] = useState(params.search ?? '');
  const [category, setCategory] = useState<string | undefined>(params.category);
  const [maxTime, setMaxTime] = useState<number | null>(null);
  const [compatible, setCompatible] = useState(true);
  const recipes = useRecipes({ search: search.trim() || undefined, category, max_time: maxTime ?? undefined, compatible, page_size: 60 });

  return (
    <Screen refreshing={recipes.isRefetching} onRefresh={() => recipes.refetch()} gap={spacing.xl}>
      <Stack.Screen options={{ title: params.title ?? 'Рецепти' }} />
      <View style={{ gap: spacing.md }}>
        <SearchField value={search} onChangeText={setSearch} placeholder="Назва страви або інгредієнт" />
        <PillRow>
          {CATS.map((c) => <Pill key={c.label} label={c.label} selected={category === c.code} onPress={() => setCategory(c.code)} />)}
        </PillRow>
        <Segmented label="Час приготування" options={TIMES} value={maxTime} onChange={setMaxTime} />
      </View>
      <ListGroup>
        <ListRow key="compat" title="Лише сумісні з моїми обмеженнями" switchValue={compatible} onSwitch={setCompatible} />
      </ListGroup>
      {recipes.isLoading ? (
        <LoadingState />
      ) : recipes.isError ? (
        <ErrorState message={errorMessage(recipes.error)} onRetry={() => recipes.refetch()} />
      ) : !recipes.data?.results.length ? (
        <EmptyState icon={{ ios: 'fork.knife', android: 'restaurant' }} title="Рецептів не знайдено" message="Спробуйте змінити пошук або фільтри." />
      ) : (
        <View>
          <Text variant="footnote" style={{ marginBottom: spacing.xs }}>Знайдено: {recipes.data.count}</Text>
          {recipes.data.results.map((r, i) => (
            <Fragment key={r.id}>
              {i > 0 ? <RowSeparator /> : null}
              <RecipeRow item={r} onPress={() => router.push(`/recipe/${r.id}`)} />
            </Fragment>
          ))}
        </View>
      )}
    </Screen>
  );
}
