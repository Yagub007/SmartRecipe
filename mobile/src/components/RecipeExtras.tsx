import { router } from 'expo-router';
import { useState } from 'react';
import { LayoutAnimation, ScrollView, StyleSheet, View } from 'react-native';

import { useRecipeSubstitutions, useSimilarRecipes } from '@/api/hooks';
import type { SimilarRecipe, SubstitutionItem } from '@/api/types';
import { colors, radii, spacing } from '@/theme';
import { formatMinutes } from '@/utils/format';

import { DietLabel } from './Badge';
import { Icon } from './Icon';
import { RecipeImage } from './RecipeImage';
import { Text } from './Text';
import { Touchable } from './Touchable';

const ratioText = (r: number) => (r === 1 ? '1:1' : `×${String(r).replace('.', ',')}`);

/** «Чим замінити»: only substitutes that passed the deterministic dietary check on the server. */
export function SubstitutionsSection({ recipeId }: { recipeId: number }) {
  const subs = useRecipeSubstitutions(recipeId);
  const [open, setOpen] = useState(false);
  const items = subs.data?.items ?? [];
  if (!items.length) return null;
  const conflicts = items.filter((i) => i.needs_replacement);
  const shown = open ? items : (conflicts.length ? conflicts : items).slice(0, 3);

  return (
    <View style={{ gap: spacing.md }}>
      <View style={styles.head}>
        <Text variant="title2" accessibilityRole="header">Чим замінити</Text>
        {items.length > shown.length || open ? (
          <Touchable hitSlop={10} accessibilityState={{ expanded: open }} accessibilityLabel={open ? 'Згорнути' : 'Показати всі заміни'}
            onPress={() => { LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut); setOpen((o) => !o); }}>
            <Text variant="subhead" tone="accent" weight="500">{open ? 'Згорнути' : `Усі (${items.length})`}</Text>
          </Touchable>
        ) : null}
      </View>
      <Text variant="footnote" tone="secondary">
        {subs.data?.has_restrictions
          ? 'Показано лише заміни, які пройшли перевірку за вашими обмеженнями.'
          : 'Вкажіть обмеження в профілі — і заміни підбиратимуться з їх урахуванням.'}
      </Text>
      <View style={{ gap: spacing.lg }}>
        {shown.map((item) => <SubstitutionRow key={item.ingredient_id} item={item} />)}
      </View>
    </View>
  );
}

function SubstitutionRow({ item }: { item: SubstitutionItem }) {
  return (
    <View style={{ gap: 6 }} accessible accessibilityLabel={`${item.name}: ${item.substitutes.map((s) => s.name).join(', ') || 'безпечних замін немає'}`}>
      <View style={styles.inline}>
        {item.needs_replacement ? <Icon ios="exclamationmark.triangle" android="warning_amber" size={13} color={colors.warning} /> : null}
        <Text variant="headline" style={{ flex: 1 }}>{item.name}</Text>
        {item.is_optional ? <Text variant="caption" tone="tertiary">за бажанням</Text> : null}
      </View>
      {item.needs_replacement && item.reason ? <Text variant="footnote" tone="warning">{item.reason}</Text> : null}
      {item.no_safe_substitute ? (
        <Text variant="footnote" tone="secondary">Безпечної заміни в базі немає — краще обрати інший рецепт.</Text>
      ) : (
        item.substitutes.map((s) => (
          <View key={s.ingredient_id} style={styles.sub}>
            <Icon ios="arrow.turn.down.right" android="subdirectory_arrow_right" size={12} color={colors.sage} />
            <View style={{ flex: 1, gap: 1 }}>
              <Text variant="subhead">
                {s.name} <Text variant="footnote" tone="tertiary">{ratioText(s.ratio)}</Text>
                {s.in_pantry ? <Text variant="footnote" tone="accent">  · є у вас</Text> : null}
              </Text>
              {s.note ? <Text variant="footnote" tone="secondary">{s.note}</Text> : null}
            </View>
          </View>
        ))
      )}
    </View>
  );
}

/** «Схожі рецепти»: content-based similarity (TF-IDF over ingredients, tags and category). */
export function SimilarSection({ recipeId }: { recipeId: number }) {
  const similar = useSimilarRecipes(recipeId);
  const items = similar.data?.results ?? [];
  if (!items.length) return null;
  return (
    <View style={{ gap: spacing.md }}>
      <Text variant="title2" accessibilityRole="header">Схожі рецепти</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.bleed} contentContainerStyle={styles.carousel}>
        {items.map((r) => <SimilarTile key={r.id} item={r} />)}
      </ScrollView>
      <Text variant="caption" tone="tertiary">Подібність за інгредієнтами, тегами й типом страви (TF-IDF, косинусна міра).</Text>
    </View>
  );
}

function SimilarTile({ item }: { item: SimilarRecipe }) {
  const shared = item.shared_ingredients.filter((n) => n !== 'Сіль').slice(0, 2).map((n) => n.toLowerCase());
  return (
    <Touchable feedback="scale" style={{ width: 176, gap: spacing.sm }} onPress={() => router.push(`/recipe/${item.id}`)}
      accessibilityLabel={`${item.name}. Схожість ${Math.round(item.similarity * 100)}%`}>
      <View>
        <RecipeImage slug={item.slug} imageUrl={item.image_url} category={item.category} aspectRatio={4 / 3} radius={radii.lg} />
        <View style={styles.simBadge}>
          <Text variant="caption" weight="700" style={{ color: colors.accent }}>{Math.round(item.similarity * 100)}%</Text>
        </View>
      </View>
      <View style={{ gap: 2 }}>
        <Text variant="headline" numberOfLines={2}>{item.name}</Text>
        <Text variant="footnote" numberOfLines={1}>{[formatMinutes(item.total_time), shared.length ? `спільне: ${shared.join(', ')}` : null].filter(Boolean).join(' · ')}</Text>
        <DietLabel status={item.diet.status} />
      </View>
    </Touchable>
  );
}

const styles = StyleSheet.create({
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  inline: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  sub: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.sm, paddingLeft: spacing.xs },
  bleed: { marginHorizontal: -spacing.gutter, flexGrow: 0 },
  carousel: { paddingHorizontal: spacing.gutter, gap: spacing.md },
  simBadge: {
    position: 'absolute', top: spacing.sm, right: spacing.sm, minWidth: 36, height: 22, paddingHorizontal: 6, borderRadius: 11,
    backgroundColor: colors.glass, alignItems: 'center', justifyContent: 'center',
  },
});
