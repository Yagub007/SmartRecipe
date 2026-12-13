import { useState } from 'react';
import { Alert, View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useAddExclusion, useExclusions, useIngredientSearch, useRemoveExclusion } from '@/api/hooks';
import { Icon } from '@/components/Icon';
import { SearchField } from '@/components/Input';
import { ListGroup, ListRow } from '@/components/List';
import { Segmented } from '@/components/Pill';
import { Screen } from '@/components/Screen';
import { Text } from '@/components/Text';
import { Touchable } from '@/components/Touchable';
import { colors, spacing } from '@/theme';

export default function Exclusions() {
  const exclusions = useExclusions();
  const add = useAddExclusion();
  const remove = useRemoveExclusion();
  const [search, setSearch] = useState('');
  const [reason, setReason] = useState<'allergy' | 'dislike'>('dislike');
  const results = useIngredientSearch(search.trim());
  const excludedIds = new Set((exclusions.data ?? []).map((e) => e.ingredient.id));

  return (
    <Screen contentContainerStyle={{ paddingTop: spacing.lg }} gap={spacing.xxl}>
      <Text variant="subhead" tone="secondary">
        Рецепти з цими продуктами ніколи не рекомендуються. «Алергія» додатково приховує рецепти з неповними даними про склад.
      </Text>

      {exclusions.data?.length ? (
        <ListGroup header="Виключено">
          {exclusions.data.map((e) => (
            <ListRow key={e.id} title={e.ingredient.name} subtitle={e.reason_label}
              right={
                <Touchable onPress={() => remove.mutate(e.id, { onError: (err) => Alert.alert('Помилка', errorMessage(err)) })} hitSlop={12}
                  accessibilityLabel={`Прибрати ${e.ingredient.name}`}>
                  <Icon ios="minus.circle" android="remove_circle_outline" size={20} color={colors.danger} />
                </Touchable>
              } />
          ))}
        </ListGroup>
      ) : null}

      <View style={{ gap: spacing.md }}>
        <Text variant="overline">Додати</Text>
        <Segmented label="Причина" value={reason} onChange={setReason}
          options={[{ value: 'dislike', label: 'Не люблю' }, { value: 'allergy', label: 'Алергія (суворо)' }]} />
        <SearchField value={search} onChangeText={setSearch} placeholder="Знайти інгредієнт" />
        {search.trim() && results.data?.results.length ? (
          <ListGroup>
            {results.data.results.slice(0, 12).map((ing) => {
              const done = excludedIds.has(ing.id);
              return (
                <ListRow key={ing.id} title={ing.name} titleTone={done ? 'secondary' : 'primary'} value={done ? 'Вже виключено' : null}
                  onPress={done ? undefined : () => add.mutate({ ingredient_id: ing.id, reason }, { onSuccess: () => setSearch(''), onError: (e) => Alert.alert('Помилка', errorMessage(e)) })} />
              );
            })}
          </ListGroup>
        ) : null}
      </View>
    </Screen>
  );
}
