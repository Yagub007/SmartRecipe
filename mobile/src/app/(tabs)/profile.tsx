import { router } from 'expo-router';
import { useState } from 'react';
import { Alert, StyleSheet, View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useExclusions, useMe, useMyRestrictions, useRestrictions, useSetMyRestrictions, useUpdateMe } from '@/api/hooks';
import type { Restriction, User } from '@/api/types';
import { useAuth } from '@/auth/AuthContext';
import { Button } from '@/components/Button';
import { Input } from '@/components/Input';
import { Segmented } from '@/components/Pill';
import { ListGroup, ListRow } from '@/components/List';
import { Screen } from '@/components/Screen';
import { Text } from '@/components/Text';
import { colors, spacing } from '@/theme';

const TIMES: (number | null)[] = [null, 15, 30, 45, 60, 90];
const timeLabel = (t: number | null) => (t ? `до ${t} хв` : 'Без обмеження');

const KINDS: Record<Restriction['kind'], { header: string; footer: string }> = {
  allergy: { header: 'Алергії', footer: 'Сувора перевірка: рецепти з цими алергенами або з неповними даними про склад ніколи не показуються.' },
  intolerance: { header: 'Непереносимість', footer: 'Рецепти з цими компонентами виключаються; «може містити сліди» позначається окремо.' },
  diet: { header: 'Харчові вподобання', footer: 'Виключаються продукти відповідного походження.' },
};

export default function Profile() {
  const { signOut, setUser } = useAuth();
  const me = useMe();
  const all = useRestrictions();
  const mine = useMyRestrictions();
  const exclusions = useExclusions();
  const setMine = useSetMyRestrictions();
  const updateMe = useUpdateMe();
  const [editingName, setEditingName] = useState<string | null>(null);
  const [nameError, setNameError] = useState<string>();
  const [timeOpen, setTimeOpen] = useState(false);

  const selected = new Set((mine.data ?? []).map((r) => r.code));
  const toggle = (code: string) => {
    const next = new Set(selected);
    if (next.has(code)) next.delete(code);
    else next.add(code);
    setMine.mutate([...next], { onError: (e) => Alert.alert('Не вдалося зберегти', errorMessage(e)) });
  };

  const save = (patch: Partial<Pick<User, 'name' | 'preferred_cooking_time'>>, after?: () => void) =>
    updateMe.mutate(patch, {
      onSuccess: (u) => { setUser(u); setNameError(undefined); after?.(); },
      onError: (e) => (patch.name !== undefined ? setNameError(errorMessage(e)) : Alert.alert('Не вдалося зберегти', errorMessage(e))),
    });

  const user = me.data;
  return (
    <Screen tabRoot title="Профіль" refreshing={me.isRefetching} onRefresh={() => { void me.refetch(); void mine.refetch(); void exclusions.refetch(); }}
      gap={spacing.xxl + 4}>
      <View style={styles.account}>
        <View style={styles.avatar}><Text variant="title2" tone="accent">{(user?.name ?? '·')[0]?.toUpperCase()}</Text></View>
        <View style={{ flex: 1 }}>
          <Text variant="headline" numberOfLines={1}>{user?.name ?? ' '}</Text>
          <Text variant="footnote" numberOfLines={1}>{user?.email ?? ' '}</Text>
        </View>
      </View>

      {editingName !== null ? (
        <View style={{ gap: spacing.md }}>
          <Input label="Імʼя" value={editingName} onChangeText={setEditingName} error={nameError} autoFocus returnKeyType="done"
            onSubmitEditing={() => editingName.trim() && save({ name: editingName.trim() }, () => setEditingName(null))} />
          <View style={{ flexDirection: 'row', gap: spacing.md }}>
            <Button title="Скасувати" variant="secondary" style={{ flex: 1 }} onPress={() => { setEditingName(null); setNameError(undefined); }} />
            <Button title="Зберегти" style={{ flex: 1 }} loading={updateMe.isPending} disabled={!editingName.trim()}
              onPress={() => save({ name: editingName.trim() }, () => setEditingName(null))} />
          </View>
        </View>
      ) : null}

      <ListGroup header="Акаунт">
        <ListRow key="name" title="Імʼя" value={user?.name} accessory="chevron" onPress={() => setEditingName(user?.name ?? '')} />
        <ListRow key="time" title="Бажаний час приготування" value={timeLabel(user?.preferred_cooking_time ?? null)}
          accessory="chevron" onPress={() => setTimeOpen((o) => !o)} />
      </ListGroup>
      {timeOpen ? (
        <View style={{ gap: spacing.sm, marginTop: -spacing.md }}>
          <Segmented label="Бажаний час приготування" value={user?.preferred_cooking_time ?? null}
            options={TIMES.map((t) => ({ value: t, label: t ? String(t) : '—' }))}
            onChange={(t) => save({ preferred_cooking_time: t })} />
          <Text variant="footnote" tone="secondary">Хвилини. Використовується, коли в запиті час не вказано.</Text>
        </View>
      ) : null}

      {(['allergy', 'intolerance', 'diet'] as const).map((kind) => {
        const items = (all.data ?? []).filter((r) => r.kind === kind);
        if (!items.length) return null;
        return (
          <ListGroup key={kind} header={KINDS[kind].header} footer={KINDS[kind].footer}>
            {items.map((r) => (
              <ListRow key={r.code} title={r.name} accessory="check" checked={selected.has(r.code)} onPress={() => toggle(r.code)} />
            ))}
          </ListGroup>
        );
      })}

      <ListGroup header="Окремі продукти" footer={!selected.size && !exclusions.data?.length ? 'Обмеження не вказані — рецепти не перевіряються на алергени.' : undefined}>
        <ListRow key="excl" title="Виключені інгредієнти"
          value={exclusions.data?.length ? String(exclusions.data.length) : 'Немає'} accessory="chevron" onPress={() => router.push('/exclusions')} />
      </ListGroup>

      <ListGroup>
        <ListRow key="plan" icon={{ ios: 'calendar', android: 'calendar_month' }} title="План харчування на тиждень" accessory="chevron" onPress={() => router.push('/meal-plan')} />
        <ListRow key="shop" icon={{ ios: 'cart', android: 'shopping_cart' }} title="Список покупок" accessory="chevron" onPress={() => router.push('/shopping-list')} />
        <ListRow key="hist" icon={{ ios: 'clock.arrow.circlepath', android: 'history' }} title="Історія рекомендацій" accessory="chevron" onPress={() => router.push('/history')} />
        <ListRow key="cat" icon={{ ios: 'book', android: 'menu_book' }} title="Усі рецепти" accessory="chevron" onPress={() => router.push('/recipes')} />
        <ListRow key="ml" icon={{ ios: 'cpu', android: 'memory' }} title="Аналітика ML" subtitle="Як навчено власні моделі та їхня точність" accessory="chevron" onPress={() => router.push('/ml-analytics')} />
      </ListGroup>

      <ListGroup>
        <ListRow key="out" title="Вийти" destructive centered onPress={() => Alert.alert('Вийти з акаунта?', undefined, [
          { text: 'Скасувати', style: 'cancel' },
          { text: 'Вийти', style: 'destructive', onPress: () => void signOut() },
        ])} />
      </ListGroup>

      <Text variant="caption" tone="tertiary" style={{ textAlign: 'center' }}>
        SmartRecipe не замінює консультацію лікаря. Якщо маєте алергію, завжди перевіряйте склад продуктів.
      </Text>
    </Screen>
  );
}

const styles = StyleSheet.create({
  account: { flexDirection: 'row', alignItems: 'center', gap: spacing.md + 2 },
  avatar: { width: 56, height: 56, borderRadius: 28, backgroundColor: colors.sageSurface, alignItems: 'center', justifyContent: 'center' },
});
