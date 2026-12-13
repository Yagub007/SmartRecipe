import { useState } from 'react';
import { Alert, StyleSheet, TextInput, View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useAddShoppingItem, useDeleteShoppingItem, useShoppingBulk, useShoppingList, useUpdateShoppingItem } from '@/api/hooks';
import type { ShoppingItem } from '@/api/types';
import { Button } from '@/components/Button';
import { Icon } from '@/components/Icon';
import { Input } from '@/components/Input';
import { ListGroup } from '@/components/List';
import { Screen } from '@/components/Screen';
import { EmptyState, ErrorState, LoadingState } from '@/components/States';
import { Text } from '@/components/Text';
import { haptic, Touchable } from '@/components/Touchable';
import { colors, radii, spacing } from '@/theme';
import { formatQuantity, UNIT_LABELS } from '@/utils/format';

export default function ShoppingList() {
  const list = useShoppingList();
  const add = useAddShoppingItem();
  const update = useUpdateShoppingItem();
  const remove = useDeleteShoppingItem();
  const bulk = useShoppingBulk();
  const [name, setName] = useState('');
  const [editing, setEditing] = useState<number | null>(null);
  const [qty, setQty] = useState('');

  const items = list.data ?? [];
  const toBuy = items.filter((i) => !i.is_purchased);
  const bought = items.filter((i) => i.is_purchased);

  const submitNew = () => {
    if (!name.trim()) return;
    add.mutate({ name: name.trim() }, { onSuccess: () => setName(''), onError: (e) => Alert.alert('Помилка', errorMessage(e)) });
  };
  const saveQty = (item: ShoppingItem) => {
    const n = Number(qty.replace(',', '.'));
    setEditing(null);
    if (!qty.trim() || !Number.isFinite(n) || n <= 0) return;
    update.mutate({ id: item.id, quantity: n, unit: item.unit ?? 'pcs' }, { onError: (e) => Alert.alert('Помилка', errorMessage(e)) });
  };
  const confirmRemove = (item: ShoppingItem) => Alert.alert('Видалити позицію?', item.name, [
    { text: 'Скасувати', style: 'cancel' },
    { text: 'Видалити', style: 'destructive', onPress: () => remove.mutate(item.id) },
  ]);

  const Row = (item: ShoppingItem) => (
    <View key={item.id} style={styles.row}>
      <Touchable onPress={() => { haptic('selection'); update.mutate({ id: item.id, is_purchased: !item.is_purchased }); }} hitSlop={10}
        accessibilityRole="checkbox" accessibilityState={{ checked: item.is_purchased }} accessibilityLabel={item.name}>
        <Icon ios={item.is_purchased ? 'checkmark.circle.fill' : 'circle'} android={item.is_purchased ? 'check_circle' : 'radio_button_unchecked'}
          size={23} color={item.is_purchased ? colors.accent : colors.textTertiary} />
      </Touchable>
      <Touchable feedback="dim" onLongPress={() => confirmRemove(item)} accessibilityHint="Утримуйте, щоб видалити" style={{ flex: 1, gap: 1 }}>
        <Text variant="body" style={item.is_purchased ? styles.struck : undefined}>{item.name}</Text>
        {item.source_label ? <Text variant="footnote" tone="tertiary" numberOfLines={1}>для: {item.source_label}</Text> : null}
      </Touchable>
      {editing === item.id ? (
        <View style={styles.qtyEdit}>
          <TextInput autoFocus value={qty} onChangeText={setQty} keyboardType="decimal-pad" onBlur={() => saveQty(item)}
            onSubmitEditing={() => saveQty(item)} style={styles.qtyInput} accessibilityLabel="Кількість" selectionColor={colors.accent} />
          <Text variant="footnote">{UNIT_LABELS[item.unit ?? 'pcs']}</Text>
        </View>
      ) : (
        <Touchable onPress={() => { setEditing(item.id); setQty(item.quantity != null ? formatQuantity(item.quantity) : ''); }}
          accessibilityLabel={`Змінити кількість: ${item.display || 'не вказано'}`} hitSlop={8} style={styles.qty}>
          <Text variant="subhead" tone={item.display ? 'secondary' : 'tertiary'}>{item.display ? item.display.replace('.', ',') : 'к-сть'}</Text>
        </Touchable>
      )}
    </View>
  );

  return (
    <Screen refreshing={list.isRefetching} onRefresh={() => list.refetch()} gap={spacing.xxl}>
      <Input placeholder="Додати позицію" value={name} onChangeText={setName} returnKeyType="done" onSubmitEditing={submitNew}
        leftIcon={{ ios: 'plus', android: 'add' }}
        right={name.trim() ? (
          <Touchable onPress={submitNew} accessibilityLabel="Додати" hitSlop={10}><Text variant="subhead" tone="accent" weight="600">Додати</Text></Touchable>
        ) : undefined} />

      {list.isLoading ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState message={errorMessage(list.error)} onRetry={() => list.refetch()} />
      ) : items.length === 0 ? (
        <EmptyState icon={{ ios: 'cart', android: 'shopping_cart' }} title="Список порожній"
          message="На сторінці рецепта натисніть «Додати до покупок» — сюди потрапить лише те, чого бракує." />
      ) : (
        <>
          <ListGroup header={`Купити · ${toBuy.length}`}>
            {toBuy.length ? toBuy.map(Row) : [<View key="done" style={styles.row}><Text variant="subhead" tone="secondary">Усе куплено</Text></View>]}
          </ListGroup>
          {bought.length ? (
            <View style={{ gap: spacing.md }}>
              <ListGroup header={`Куплено · ${bought.length}`}>{bought.map(Row)}</ListGroup>
              <Button title="Перенести куплене в кухню" variant="secondary" icon={{ ios: 'refrigerator', android: 'kitchen' }}
                loading={bulk.isPending && bulk.variables === 'move-to-pantry'}
                onPress={() => bulk.mutate('move-to-pantry', {
                  onSuccess: (r) => Alert.alert('Перенесено', `Додано до кухні: ${r.moved ?? 0}.${r.skipped?.length ? `\nБез кількості чи невідомі: ${r.skipped.join(', ')}.` : ''}`),
                  onError: (e) => Alert.alert('Помилка', errorMessage(e)),
                })} />
              <Button title="Очистити куплене" variant="plain" onPress={() => bulk.mutate('clear-purchased', { onError: (e) => Alert.alert('Помилка', errorMessage(e)) })} />
            </View>
          ) : null}
          <Text variant="footnote" tone="tertiary" style={{ textAlign: 'center' }}>Утримуйте позицію, щоб видалити її.</Text>
        </>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingHorizontal: spacing.lg, minHeight: 52, paddingVertical: spacing.sm },
  struck: { textDecorationLine: 'line-through', color: colors.textTertiary },
  qty: { paddingHorizontal: spacing.sm, paddingVertical: 4, borderRadius: radii.xs },
  qtyEdit: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  qtyInput: { minWidth: 56, borderBottomWidth: 1, borderBottomColor: colors.accent, fontSize: 16, paddingVertical: 2, textAlign: 'right', color: colors.text },
});
