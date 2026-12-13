import { router } from 'expo-router';
import { Fragment, useState } from 'react';
import { Alert, View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useFavorites, useToggleFavorite } from '@/api/hooks';
import { IconButton } from '@/components/Button';
import { SearchField } from '@/components/Input';
import { Pill, PillRow } from '@/components/Pill';
import { RecipeRow, RowSeparator } from '@/components/RecipeCards';
import { Screen } from '@/components/Screen';
import { EmptyState, ErrorState, LoadingState } from '@/components/States';
import { spacing } from '@/theme';
import { plural } from '@/utils/format';

const CATS = [
  { code: undefined, label: 'Усі' }, { code: 'breakfast', label: 'Сніданки' }, { code: 'main', label: 'Основні' },
  { code: 'soup', label: 'Супи' }, { code: 'salad', label: 'Салати' }, { code: 'dessert', label: 'Десерти' },
] as const;

export default function Favorites() {
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState<string | undefined>(undefined);
  const favorites = useFavorites({ search: search.trim() || undefined, category });
  const toggle = useToggleFavorite();
  const filtered = !!(search.trim() || category);
  const count = favorites.data?.count ?? 0;
  const showControls = filtered || count > 0;

  const remove = (id: number, name: string) =>
    Alert.alert('Прибрати зі збережених?', `«${name}»`, [
      { text: 'Скасувати', style: 'cancel' },
      { text: 'Прибрати', style: 'destructive', onPress: () => toggle.mutate({ id, favorite: false }, { onError: (e) => Alert.alert('Помилка', errorMessage(e)) }) },
    ]);

  return (
    <Screen tabRoot title="Збережені"
      subtitle={!filtered && count ? `${count} ${plural(count, ['рецепт', 'рецепти', 'рецептів'])}` : undefined}
      refreshing={favorites.isRefetching} onRefresh={() => favorites.refetch()} gap={spacing.xl}>
      {showControls ? (
        <View style={{ gap: spacing.md }}>
          <SearchField value={search} onChangeText={setSearch} placeholder="Пошук серед збережених" />
          <PillRow>
            {CATS.map((c) => <Pill key={c.label} label={c.label} selected={category === c.code} onPress={() => setCategory(c.code)} />)}
          </PillRow>
        </View>
      ) : null}
      {favorites.isLoading ? (
        <LoadingState />
      ) : favorites.isError ? (
        <ErrorState message={errorMessage(favorites.error)} onRetry={() => favorites.refetch()} />
      ) : !favorites.data?.results.length ? (
        filtered ? (
          <EmptyState icon={{ ios: 'magnifyingglass', android: 'search' }} title="Нічого не знайдено" message="Змініть пошук або фільтр." />
        ) : (
          <EmptyState icon={{ ios: 'heart', android: 'favorite_border' }} title="Поки нічого не збережено"
            message="Натисніть ♡ на сторінці рецепта, щоб повернутися до нього пізніше."
            action={{ title: 'Переглянути рецепти', onPress: () => router.push('/recipes') }} />
        )
      ) : (
        <View>
          {favorites.data.results.map((r, i) => (
            <Fragment key={r.id}>
              {i > 0 ? <RowSeparator /> : null}
              <RecipeRow item={r} onPress={() => router.push(`/recipe/${r.id}`)}
                right={<IconButton ios="heart.fill" android="favorite" label={`Прибрати ${r.name} зі збережених`} size={32} onPress={() => remove(r.id, r.name)} />} />
            </Fragment>
          ))}
        </View>
      )}
    </Screen>
  );
}
