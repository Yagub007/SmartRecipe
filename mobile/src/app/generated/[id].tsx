import { router, useLocalSearchParams } from 'expo-router';
import { Alert, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { errorMessage } from '@/api/client';
import { useAddMissingToShopping, useSaveGenerated } from '@/api/hooks';
import { Button } from '@/components/Button';
import { RecipeDetailView } from '@/components/RecipeDetailView';
import { EmptyState } from '@/components/States';
import { haptic } from '@/components/Touchable';
import { getGenerated } from '@/store/generatedRecipes';
import { colors, spacing } from '@/theme';

export default function GeneratedRecipeScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const entry = getGenerated(id);
  const insets = useSafeAreaInsets();
  const save = useSaveGenerated();
  const addMissing = useAddMissingToShopping();

  if (!entry) {
    return (
      <View style={{ flex: 1, backgroundColor: colors.background, paddingTop: insets.top + 80 }}>
        <EmptyState title="Ідея більше недоступна" message="Ідеї від ШІ зберігаються лише до перезапуску застосунку. Згенеруйте нові рекомендації."
          action={{ title: 'До підбору', onPress: () => router.replace('/recommend') }} />
      </View>
    );
  }
  const { item, requestId } = entry;
  const missing = item.ingredients.filter((i) => !i.is_optional && (i.status === 'missing' || i.status === 'partial'));
  const allResolved = item.ingredients.every((i) => i.ingredient_id != null);

  return (
    <RecipeDetailView
      item={item}
      servings={item.servings}
      showScore
      actions={
        <View style={{ gap: spacing.sm }}>
          {missing.length ? (
            <Button variant="secondary" title={`Додати ${missing.length} до списку покупок`} icon={{ ios: 'cart.badge.plus', android: 'add_shopping_cart' }}
              loading={addMissing.isPending}
              onPress={() => addMissing.mutate({
                source_label: item.name,
                items: missing.map((m) => ({
                  ingredient_id: m.ingredient_id, name: m.name,
                  quantity: m.status === 'partial' ? m.missing_quantity : m.quantity,
                  unit: m.quantity != null ? m.unit : null,
                })),
              }, {
                onSuccess: () => { haptic('success'); Alert.alert('Додано до списку покупок'); },
                onError: (e) => Alert.alert('Помилка', errorMessage(e)),
              })} />
          ) : null}
          {requestId != null ? (
            <Button variant="plain" title={allResolved ? 'Зберегти у «Збережені»' : 'Зберегти неможливо: склад не розпізнано'}
              disabled={!allResolved} icon={{ ios: 'heart', android: 'favorite_border' }} loading={save.isPending}
              onPress={() => save.mutate({ requestId, key: item.key }, {
                onSuccess: (r) => router.replace(`/recipe/${r.recipe_id}`),
                onError: (e) => Alert.alert('Не вдалося зберегти', errorMessage(e)),
              })} />
          ) : null}
        </View>
      }
    />
  );
}
