import { zodResolver } from '@hookform/resolvers/zod';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { Alert, View } from 'react-native';
import { z } from 'zod';

import { ApiError, errorMessage } from '@/api/client';
import { useAddPantryItem, useDeletePantryItem, useIngredientSearch, usePantry, useUpdatePantryItem } from '@/api/hooks';
import type { Ingredient, Unit } from '@/api/types';
import { Button } from '@/components/Button';
import { Input, SearchField } from '@/components/Input';
import { ListGroup, ListRow } from '@/components/List';
import { Pill, PillRow, Segmented } from '@/components/Pill';
import { Screen } from '@/components/Screen';
import { LoadingState, Notice } from '@/components/States';
import { Text } from '@/components/Text';
import { Touchable } from '@/components/Touchable';
import { spacing } from '@/theme';
import { formatDate, isoInDays, parseUaDate, UNIT_LABELS } from '@/utils/format';

const schema = z.object({
  quantity: z
    .string()
    .trim()
    .min(1, 'Вкажіть кількість.')
    .refine((v) => /^\d+([.,]\d{1,2})?$/.test(v), 'Вкажіть число, напр. 250 або 1,5.')
    .refine((v) => Number(v.replace(',', '.')) > 0, 'Кількість має бути більшою за нуль.'),
  unit: z.enum(['g', 'kg', 'ml', 'l', 'pcs']),
  expires: z.string().trim().refine((v) => v === '' || parseUaDate(v) !== null, 'Дата у форматі ДД.ММ.РРРР.'),
});
type Form = z.infer<typeof schema>;

const EXPIRY_PRESETS = [{ label: '3 дні', days: 3 }, { label: 'Тиждень', days: 7 }, { label: 'Місяць', days: 30 }];
const ALL_UNITS: Unit[] = ['g', 'kg', 'ml', 'l', 'pcs'];

export default function PantryItemScreen() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const editing = id ? Number(id) : null;
  const pantry = usePantry();
  const existing = useMemo(() => pantry.data?.find((p) => p.id === editing), [pantry.data, editing]);
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<Ingredient | null>(null);
  const results = useIngredientSearch(search.trim());
  const add = useAddPantryItem();
  const update = useUpdatePantryItem();
  const remove = useDeletePantryItem();
  const [serverError, setServerError] = useState<string | null>(null);

  const { control, handleSubmit, setValue, reset, setError, formState: { errors } } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: { quantity: '', unit: 'g', expires: '' },
  });
  const unit = useWatch({ control, name: 'unit' });

  useEffect(() => {
    if (existing) reset({ quantity: String(existing.quantity).replace('.', ','), unit: existing.unit, expires: formatDate(existing.expires_at) });
  }, [existing, reset]);

  const choose = (ing: Ingredient) => {
    setSelected(ing);
    setValue('unit', ing.default_unit);
  };
  // When editing we only know the stored unit; the server validates any change and reports incompatible units.
  const units: Unit[] = existing ? ALL_UNITS : selected?.supported_units ?? [];

  const onSubmit = handleSubmit(async (v) => {
    setServerError(null);
    const body = { quantity: Number(v.quantity.replace(',', '.')), unit: v.unit, expires_at: v.expires ? parseUaDate(v.expires) : null };
    try {
      if (existing) await update.mutateAsync({ id: existing.id, ...body });
      else if (selected) await add.mutateAsync({ ingredient_id: selected.id, ...body });
      router.back();
    } catch (e) {
      const unitErr = e instanceof ApiError ? e.firstFieldError('unit') : undefined;
      const qtyErr = e instanceof ApiError ? e.firstFieldError('quantity') : undefined;
      if (unitErr) setError('unit', { message: unitErr });
      if (qtyErr) setError('quantity', { message: qtyErr });
      if (!unitErr && !qtyErr) setServerError(errorMessage(e));
    }
  });

  const confirmDelete = () => existing && Alert.alert('Видалити продукт?', `«${existing.ingredient.name}» буде прибрано з вашої кухні.`, [
    { text: 'Скасувати', style: 'cancel' },
    { text: 'Видалити', style: 'destructive', onPress: () => remove.mutate(existing.id, { onSuccess: () => router.back(), onError: (e) => Alert.alert('Помилка', errorMessage(e)) }) },
  ]);

  if (editing && pantry.isLoading) return <LoadingState />;
  const ingredientName = existing?.ingredient.name ?? selected?.name;

  return (
    <Screen
      contentContainerStyle={{ paddingTop: spacing.lg }}
      footer={ingredientName ? (
        <Button title={existing ? 'Зберегти зміни' : 'Додати в кухню'} size="lg" loading={add.isPending || update.isPending} onPress={() => void onSubmit()} />
      ) : undefined}>
      <Stack.Screen options={{ title: existing ? 'Змінити продукт' : 'Новий продукт' }} />

      {!ingredientName ? (
        <View style={{ gap: spacing.lg }}>
          <SearchField autoFocus value={search} onChangeText={setSearch} placeholder="Помідори, курка, сир…" />
          {results.isFetching && !results.data ? <LoadingState /> : null}
          {results.data?.results.length === 0 ? (
            <Text variant="subhead" tone="secondary" style={{ textAlign: 'center' }}>Нічого не знайдено. Спробуйте іншу назву.</Text>
          ) : null}
          {results.data?.results.length ? (
            <ListGroup>
              {results.data.results.map((ing) => (
                <ListRow key={ing.id} title={ing.name}
                  subtitle={[ing.category_label, ...ing.aliases.slice(0, 2)].join(' · ')}
                  icon={{ ios: 'plus.circle', android: 'add_circle_outline' }} onPress={() => choose(ing)} />
              ))}
            </ListGroup>
          ) : null}
        </View>
      ) : (
        <View style={{ gap: spacing.xxl }}>
          <View style={{ flexDirection: 'row', alignItems: 'flex-end', gap: spacing.md }}>
            <View style={{ flex: 1, gap: 4 }}>
              <Text variant="title1">{ingredientName}</Text>
              {selected?.allergens.length ? (
                <Text variant="footnote">
                  Алергени: {selected.allergens.map((a) => (a.presence === 'contains' ? a.label.toLowerCase() : `сліди: ${a.label.toLowerCase()}`)).join(', ')}
                </Text>
              ) : null}
            </View>
            {!existing ? (
              <Touchable onPress={() => setSelected(null)} hitSlop={10} accessibilityLabel="Обрати інший продукт">
                <Text variant="subhead" tone="accent" weight="500">Змінити</Text>
              </Touchable>
            ) : null}
          </View>

          <Controller control={control} name="quantity" render={({ field }) => (
            <Input label="Кількість" placeholder="Напр. 500" keyboardType="decimal-pad" value={field.value}
              onChangeText={field.onChange} onBlur={field.onBlur} error={errors.quantity?.message} />
          )} />

          <View style={{ gap: spacing.sm }}>
            <Text variant="footnote" weight="500" tone="primary">Одиниця виміру</Text>
            <Segmented label="Одиниця виміру" options={units.map((u) => ({ value: u, label: UNIT_LABELS[u] }))} value={unit} onChange={(u) => setValue('unit', u)} />
            {errors.unit?.message ? <Text variant="footnote" tone="danger">{errors.unit.message}</Text> : (
              <Text variant="footnote" tone="tertiary">Лише одиниці, які можна надійно перерахувати для цього продукту.</Text>
            )}
          </View>

          <View style={{ gap: spacing.md }}>
            <Controller control={control} name="expires" render={({ field }) => (
              <Input label="Придатний до (необовʼязково)" placeholder="ДД.ММ.РРРР" keyboardType="numbers-and-punctuation"
                value={field.value} onChangeText={field.onChange} onBlur={field.onBlur} error={errors.expires?.message} />
            )} />
            <PillRow>
              {EXPIRY_PRESETS.map((p) => (
                <Pill key={p.label} label={`+ ${p.label}`} onPress={() => setValue('expires', formatDate(isoInDays(p.days)), { shouldValidate: true })} />
              ))}
              <Pill label="Без дати" onPress={() => setValue('expires', '')} />
            </PillRow>
          </View>

          {serverError ? <Notice tone="danger" text={serverError} /> : null}
          {existing ? <Button title="Видалити з кухні" variant="destructive" onPress={confirmDelete} loading={remove.isPending} /> : null}
        </View>
      )}
    </Screen>
  );
}
