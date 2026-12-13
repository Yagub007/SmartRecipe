import { router } from 'expo-router';
import { useMemo, useState } from 'react';
import { ActionSheetIOS, Alert, Platform, StyleSheet, View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useDeletePantryItem, usePantry } from '@/api/hooks';
import type { PantryItem } from '@/api/types';
import { Button, IconButton } from '@/components/Button';
import { SearchField } from '@/components/Input';
import { ListGroup, ListRow } from '@/components/List';
import { Pill, PillRow } from '@/components/Pill';
import { Screen } from '@/components/Screen';
import { EmptyState, ErrorState, LoadingState } from '@/components/States';
import { Text } from '@/components/Text';
import { colors, spacing } from '@/theme';
import { expiryLabel, plural } from '@/utils/format';

const EXPIRING = '__expiring__';

export default function Kitchen() {
  const pantry = usePantry();
  const remove = useDeletePantryItem();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<string | null>(null);

  const all = useMemo(() => pantry.data ?? [], [pantry.data]);
  const expiringCount = all.filter((i) => i.days_to_expiry != null && i.days_to_expiry <= 3).length;
  const categories = useMemo(() => Array.from(new Set(all.map((i) => i.ingredient.category_label))).sort(), [all]);
  const grouped = useMemo(() => {
    const q = search.trim().toLowerCase();
    const items = all.filter((i) =>
      (!filter || (filter === EXPIRING ? i.days_to_expiry != null && i.days_to_expiry <= 3 : i.ingredient.category_label === filter))
      && (!q || i.ingredient.name.toLowerCase().includes(q)));
    const map = new Map<string, PantryItem[]>();
    for (const i of items) map.set(i.ingredient.category_label, [...(map.get(i.ingredient.category_label) ?? []), i]);
    return [...map.entries()].sort(([a], [b]) => a.localeCompare(b, 'uk'))
      .map(([k, v]) => [k, v.sort((x, y) => x.ingredient.name.localeCompare(y.ingredient.name, 'uk'))] as const);
  }, [all, search, filter]);

  const edit = (item: PantryItem) => router.push({ pathname: '/pantry-item', params: { id: String(item.id) } });
  const confirmDelete = (item: PantryItem) =>
    Alert.alert('Видалити продукт?', `«${item.ingredient.name}» буде прибрано з вашої кухні.`, [
      { text: 'Скасувати', style: 'cancel' },
      { text: 'Видалити', style: 'destructive', onPress: () => remove.mutate(item.id, { onError: (e) => Alert.alert('Помилка', errorMessage(e)) }) },
    ]);
  const actions = (item: PantryItem) => {
    if (Platform.OS === 'ios') {
      ActionSheetIOS.showActionSheetWithOptions(
        { title: item.ingredient.name, options: ['Змінити', 'Видалити', 'Скасувати'], destructiveButtonIndex: 1, cancelButtonIndex: 2 },
        (i) => (i === 0 ? edit(item) : i === 1 ? confirmDelete(item) : undefined),
      );
    } else {
      confirmDelete(item);
    }
  };

  const hasItems = all.length > 0;
  return (
    <Screen tabRoot title="Моя кухня"
      subtitle={hasItems ? `${all.length} ${plural(all.length, ['продукт', 'продукти', 'продуктів'])}${expiringCount ? ` · ${expiringCount} скоро зіпсуються` : ''}` : undefined}
      headerRight={hasItems ? (
        <>
          <IconButton ios="cart" android="shopping_cart" label="Список покупок" onPress={() => router.push('/shopping-list')} />
          <IconButton ios="plus" android="add" label="Додати продукт" tone="accent" onPress={() => router.push('/pantry-item')} />
        </>
      ) : undefined}
      refreshing={pantry.isRefetching} onRefresh={() => pantry.refetch()} gap={spacing.xl}>
      {pantry.isLoading ? (
        <LoadingState />
      ) : pantry.isError ? (
        <ErrorState message={errorMessage(pantry.error)} onRetry={() => pantry.refetch()} />
      ) : !hasItems ? (
        <View style={{ gap: spacing.xl }}>
          <EmptyState icon={{ ios: 'refrigerator', android: 'kitchen' }} title="Кухня поки порожня"
            message="Додайте продукти, які є вдома, — ми покажемо, що з них приготувати і чого бракує." />
          <Button title="Додати продукт" icon={{ ios: 'plus', android: 'add' }} onPress={() => router.push('/pantry-item')} />
          <Button title="Список покупок" variant="plain" onPress={() => router.push('/shopping-list')} />
        </View>
      ) : (
        <>
          <View style={{ gap: spacing.md }}>
            <SearchField value={search} onChangeText={setSearch} placeholder="Знайти продукт" />
            <PillRow>
              <Pill label="Усі" selected={!filter} onPress={() => setFilter(null)} />
              {expiringCount ? <Pill label="Скоро зіпсуються" count={expiringCount} selected={filter === EXPIRING} onPress={() => setFilter(filter === EXPIRING ? null : EXPIRING)} /> : null}
              {categories.length > 1 ? categories.map((c) => (
                <Pill key={c} label={c} selected={filter === c} onPress={() => setFilter(filter === c ? null : c)} />
              )) : null}
            </PillRow>
          </View>
          {grouped.length === 0 ? (
            <EmptyState icon={{ ios: 'magnifyingglass', android: 'search' }} title="Нічого не знайдено" message="Спробуйте іншу назву або фільтр." />
          ) : (
            grouped.map(([category, items]) => (
              <ListGroup key={category} header={category}>
                {items.map((item) => {
                  const exp = expiryLabel(item.days_to_expiry);
                  return (
                    <ListRow key={item.id} title={item.ingredient.name}
                      subtitle={exp ? exp.text : null}
                      value={item.display.replace('.', ',')}
                      right={exp && exp.tone !== 'neutral' ? <View style={[styles.dot, { backgroundColor: exp.tone === 'danger' ? colors.danger : colors.warning }]} /> : null}
                      onPress={() => edit(item)} onLongPress={() => actions(item)}
                      accessibilityHint="Натисніть, щоб змінити. Утримуйте для дій." />
                  );
                })}
              </ListGroup>
            ))
          )}
          <Text variant="footnote" tone="tertiary" style={{ textAlign: 'center' }}>Утримуйте продукт, щоб видалити його.</Text>
        </>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({ dot: { width: 7, height: 7, borderRadius: 4 } });
