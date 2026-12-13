import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Alert, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { errorMessage } from '@/api/client';
import { useAddMissingToShopping, useRecipe, useRecipeInteraction, useToggleFavorite } from '@/api/hooks';
import { Button, IconButton } from '@/components/Button';
import { SimilarSection, SubstitutionsSection } from '@/components/RecipeExtras';
import { RecipeDetailView } from '@/components/RecipeDetailView';
import { ErrorState, LoadingState } from '@/components/States';
import { haptic } from '@/components/Touchable';
import { colors, spacing } from '@/theme';
import { plural } from '@/utils/format';

export default function RecipeScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const recipeId = Number(id);
  const [servings, setServings] = useState<number | undefined>(undefined);
  const recipe = useRecipe(recipeId, servings);
  const favorite = useToggleFavorite();
  const addMissing = useAddMissingToShopping();
  const interaction = useRecipeInteraction();
  const insets = useSafeAreaInsets();
  const [cooked, setCooked] = useState(false);

  const data = recipe.data;
  if (recipe.isLoading) return <View style={{ flex: 1, backgroundColor: colors.background, paddingTop: insets.top + 80 }}><LoadingState /></View>;
  if (recipe.isError || !data) {
    return (
      <View style={{ flex: 1, backgroundColor: colors.background, paddingTop: insets.top + 80 }}>
        <ErrorState message={errorMessage(recipe.error)} onRetry={() => recipe.refetch()} />
      </View>
    );
  }
  const missing = data.ingredients.filter((i) => !i.is_optional && (i.status === 'missing' || i.status === 'partial')).length;
  const pantryKnown = data.availability.known;

  return (
    <RecipeDetailView
      item={data}
      servings={data.servings}
      onServingsChange={setServings}
      sourceName={data.source_name}
      headerRight={
        <IconButton ios={data.is_favorite ? 'heart.fill' : 'heart'} android={data.is_favorite ? 'favorite' : 'favorite_border'}
          label={data.is_favorite ? 'Прибрати зі збережених' : 'Зберегти рецепт'} tone="glass"
          onPress={() => {
            haptic('success');
            favorite.mutate({ id: data.id, favorite: !data.is_favorite }, { onError: (e) => Alert.alert('Помилка', errorMessage(e)) });
          }} />
      }
      actions={
        <View style={{ gap: spacing.md }}>
          {missing > 0 ? (
        <Button
          variant="secondary"
          title={pantryKnown ? `Додати відсутні (${missing}) до покупок` : `Додати ${missing} ${plural(missing, ['інгредієнт', 'інгредієнти', 'інгредієнтів'])} до покупок`}
          icon={{ ios: 'cart.badge.plus', android: 'add_shopping_cart' }}
          loading={addMissing.isPending}
          onPress={() => addMissing.mutate({ recipe_id: data.id, servings: data.servings }, {
            onSuccess: (r) => { haptic('success'); Alert.alert('Додано до списку покупок', r.merged ? `Нових позицій: ${r.added}, оновлено: ${r.merged}.` : `Нових позицій: ${r.added}.`); },
            onError: (e) => Alert.alert('Помилка', errorMessage(e)),
          })} />
          ) : null}
          <Button variant="plain" title="До плану харчування" icon={{ ios: 'calendar.badge.plus', android: 'event' }}
            onPress={() => router.push({ pathname: '/plan-add', params: { recipeId: String(data.id), name: data.name } })} />
          <SubstitutionsSection recipeId={data.id} />
        </View>
      }
      footerActions={
        <View style={{ marginTop: -spacing.md, gap: spacing.xxl }}>
          <Button variant="plain" disabled={cooked} title={cooked ? 'Позначено як приготоване' : 'Я приготував(ла) цю страву'}
            icon={{ ios: 'checkmark.circle', android: 'task_alt' }}
            onPress={() => interaction.mutate({ id: data.id, kind: 'cooked' }, {
              onSuccess: () => { setCooked(true); haptic('success'); },
              onError: (e) => Alert.alert('Помилка', errorMessage(e)),
            })} />
          <SimilarSection recipeId={data.id} />
        </View>
      }
    />
  );
}
