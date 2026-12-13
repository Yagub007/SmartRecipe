import { router } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, useWindowDimensions, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import type { IngredientLine, RecommendationItem } from '@/api/types';
import { photoCredit } from '@/media/recipePhotos';
import { colors, elevation, spacing } from '@/theme';
import { formatMinutes, formatQuantity, plural } from '@/utils/format';

import { dietMeta, Tag } from './Badge';
import { IconButton } from './Button';
import { Icon } from './Icon';
import { RecipeImage } from './RecipeImage';
import { ScoreDetails } from './ScoreBreakdown';
import { Text } from './Text';
import { haptic, Touchable } from './Touchable';

function statusText(line: IngredientLine, pantryKnown: boolean): string | null {
  switch (line.status) {
    case 'available': return 'є вдома';
    case 'declared': return 'є, за вашими словами';
    case 'assumed': return 'базовий продукт';
    case 'unknown_quantity': return 'є, кількість не перевірено';
    case 'partial': return `бракує ${formatQuantity(line.missing_quantity)} ${line.unit_label}`.trim();
    case 'missing': return line.is_optional ? 'за бажанням' : pantryKnown ? 'немає вдома' : null;
  }
}

function StatusDot({ line, pantryKnown }: { line: IngredientLine; pantryKnown: boolean }) {
  const have = ['available', 'declared', 'unknown_quantity', 'assumed'].includes(line.status);
  if (!pantryKnown && !have) return <View style={[styles.dot, { borderColor: colors.separator }]} />;
  if (line.status === 'partial') return <View style={[styles.dot, { borderColor: colors.sage, backgroundColor: colors.sageSurface }]} />;
  return <View style={[styles.dot, have ? { backgroundColor: colors.accent, borderColor: colors.accent } : { borderColor: colors.textTertiary }]} />;
}

export interface RecipeDetailViewProps {
  item: RecommendationItem;
  servings: number;
  onServingsChange?: (n: number) => void;
  /** Header action(s) floating over the photo (e.g. favourite). */
  headerRight?: React.ReactNode;
  /** Actions under the ingredients (shopping list, save…). */
  actions?: React.ReactNode;
  footerActions?: React.ReactNode;
  sourceName?: string;
  showScore?: boolean;
}

/** Editorial recipe reading view: full-bleed photo, restrained metadata, ingredients, numbered steps. */
export function RecipeDetailView({ item, servings, onServingsChange, headerRight, actions, footerActions, sourceName, showScore = false }: RecipeDetailViewProps) {
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const [done, setDone] = useState<Set<number>>(new Set());
  const pantryKnown = item.availability?.known ?? true;
  const diet = dietMeta[item.diet.status];
  const credit = photoCredit(item.slug);
  const required = item.ingredients.filter((i) => !i.is_optional);
  const optional = item.ingredients.filter((i) => i.is_optional);

  return (
    <View style={styles.flex}>
      <ScrollView contentInsetAdjustmentBehavior="never" contentContainerStyle={{ paddingBottom: insets.bottom + spacing.huge }} showsVerticalScrollIndicator={false}>
        <RecipeImage slug={item.slug} imageUrl={item.image_url} category={item.category} radius={0}
          aspectRatio={width / Math.min(width * 0.82, 420)} glyphSize={44} />

        <View style={styles.body}>
          <View style={{ gap: spacing.sm }}>
            <View style={styles.tags}>
              <Text variant="overline" tone="secondary">{item.category_label}</Text>
              {item.source === 'generated' || !item.is_verified ? <Tag label="Ідея ШІ · не перевірено вручну" tone="accent" /> : null}
            </View>
            <Text variant="title1" accessibilityRole="header">{item.name}</Text>
            {item.description ? <Text variant="callout" tone="secondary">{item.description}</Text> : null}
          </View>

          <View style={styles.meta}>
            <Meta value={formatMinutes(item.total_time)} label="час" />
            <View style={styles.vsep} />
            <Meta value={`${servings}`} label={plural(servings, ['порція', 'порції', 'порцій'])} />
            <View style={styles.vsep} />
            <Meta value={item.difficulty_label} label="складність" />
          </View>

          {item.highlights?.length ? (
            <View style={{ gap: 6 }}>
              {item.highlights.filter((h) => !h.startsWith('Приготування')).map((h) => (
                <View key={h} style={styles.inline}>
                  <Icon ios="checkmark" android="check" size={12} color={colors.sage} />
                  <Text variant="subhead" tone="secondary" style={{ flex: 1 }}>{h}</Text>
                </View>
              ))}
              {(item.reason_source === 'llm' || item.reason_source === 'ml') && item.reason ? <Text variant="subhead">{item.reason}</Text> : null}
            </View>
          ) : null}

          <View style={styles.diet} accessibilityRole="summary">
            <View style={styles.inline}>
              <Icon ios={diet.ios} android={diet.android} size={15} color={diet.color} />
              <Text variant="subhead" weight="600" style={{ color: item.diet.status === 'no_restrictions' ? colors.text : diet.color }}>{item.diet.label}</Text>
            </View>
            {item.diet.issues.length ? (
              item.diet.issues.slice(0, 5).map((i) => <Text key={i.message} variant="footnote" tone="secondary">{i.message}</Text>)
            ) : item.diet.status === 'no_restrictions' ? (
              <Touchable onPress={() => router.push('/profile')} accessibilityLabel="Вказати обмеження у профілі">
                <Text variant="footnote" tone="secondary">Вкажіть алергії та вподобання в профілі — і ми перевірятимемо кожен інгредієнт.</Text>
              </Touchable>
            ) : (
              <Text variant="footnote" tone="secondary">Кожен інгредієнт перевірено за вашими обмеженнями.</Text>
            )}
          </View>
          {item.warnings.map((w) => <Text key={w} variant="footnote" tone="warning">{w}</Text>)}

          <View style={{ gap: spacing.md }}>
            <View style={styles.sectionHead}>
              <Text variant="title2" accessibilityRole="header">Інгредієнти</Text>
              {onServingsChange ? (
                <View style={styles.stepper} accessibilityLabel={`Порцій: ${servings}`}>
                  <StepBtn ios="minus" android="remove" label="Менше порцій" disabled={servings <= 1} onPress={() => onServingsChange(servings - 1)} />
                  <Text variant="subhead" weight="600" style={{ minWidth: 22, textAlign: 'center' }}>{servings}</Text>
                  <StepBtn ios="plus" android="add" label="Більше порцій" disabled={servings >= 20} onPress={() => onServingsChange(servings + 1)} />
                </View>
              ) : null}
            </View>
            {!pantryKnown ? (
              <Text variant="footnote" tone="tertiary">Кухня порожня, тому наявність продуктів не перевірено.</Text>
            ) : null}
            <View>
              {[...required, ...optional].map((line, idx) => {
                const st = statusText(line, pantryKnown);
                return (
                  <View key={`${line.name}-${idx}`} style={[styles.ingRow, idx > 0 && styles.ingSep]}
                    accessible accessibilityLabel={`${line.name}, ${line.display}${st ? `, ${st}` : ''}`}>
                    <StatusDot line={line} pantryKnown={pantryKnown} />
                    <View style={{ flex: 1, gap: 1 }}>
                      <Text variant="body">{line.name}</Text>
                      {st || line.note ? (
                        <Text variant="footnote" tone={line.status === 'missing' || line.status === 'partial' ? 'secondary' : 'tertiary'}>
                          {[st, line.note].filter(Boolean).join(' · ')}
                        </Text>
                      ) : null}
                    </View>
                    <Text variant="subhead" tone="secondary" style={{ fontVariant: ['tabular-nums'] }}>{line.display.replace('.', ',')}</Text>
                  </View>
                );
              })}
            </View>
            {actions}
          </View>

          <View style={{ gap: spacing.lg }}>
            <Text variant="title2" accessibilityRole="header">Приготування</Text>
            {item.steps.map((step, i) => {
              const isDone = done.has(i);
              return (
                <Touchable key={i} feedback="dim" onPress={() => {
                  haptic('selection');
                  setDone((s) => { const n = new Set(s); if (n.has(i)) n.delete(i); else n.add(i); return n; });
                }} accessibilityRole="checkbox" accessibilityState={{ checked: isDone }} accessibilityLabel={`Крок ${i + 1}. ${step}`} style={styles.step}>
                  <Text variant="title3" style={[styles.stepNum, isDone && { color: colors.sage }]}>{isDone ? '✓' : i + 1}</Text>
                  <Text variant="body" style={[{ flex: 1 }, isDone && { color: colors.textTertiary }]}>{step}</Text>
                </Touchable>
              );
            })}
          </View>

          {footerActions}
          {showScore ? <ScoreDetails score={item.score} rankingSource={item.ranking_source} factors={item.ml_factors} /> : null}

          <View style={{ gap: 4 }}>
            <Text variant="caption" tone="tertiary">
              Джерело: {sourceName || (item.source === 'generated' ? 'Згенеровано ШІ, не перевірено вручну' : 'Кураторська добірка SmartRecipe')}
            </Text>
            {credit ? <Text variant="caption" tone="tertiary">{credit}</Text> : null}
          </View>
        </View>
      </ScrollView>

      <View style={[styles.topBar, { top: insets.top + spacing.xs }]} pointerEvents="box-none">
        <View style={elevation.floating}>
          <IconButton ios="chevron.left" android="arrow_back" label="Назад" tone="glass" onPress={() => router.back()} />
        </View>
        <View style={[styles.inline, elevation.floating]}>{headerRight}</View>
      </View>
    </View>
  );
}

function Meta({ value, label }: { value: string; label: string }) {
  return (
    <View style={styles.metaItem}>
      <Text variant="headline" numberOfLines={1}>{value}</Text>
      <Text variant="caption" tone="secondary" numberOfLines={1}>{label}</Text>
    </View>
  );
}

function StepBtn({ ios, android, onPress, disabled, label }: { ios: string; android: string; onPress: () => void; disabled?: boolean; label: string }) {
  return (
    <Touchable onPress={() => { haptic('selection'); onPress(); }} disabled={disabled} hitSlop={8} accessibilityLabel={label}
      style={[styles.stepBtn, disabled && { opacity: 0.35 }]}>
      <Icon ios={ios} android={android} size={13} color={colors.accent} />
    </Touchable>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.background },
  body: { paddingHorizontal: spacing.gutter, paddingTop: spacing.xxl, gap: spacing.xxl + 4 },
  tags: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, flexWrap: 'wrap' },
  meta: { flexDirection: 'row', alignItems: 'center', paddingVertical: spacing.md, borderTopWidth: StyleSheet.hairlineWidth, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: colors.separator },
  metaItem: { flex: 1, alignItems: 'center', gap: 2 },
  vsep: { width: StyleSheet.hairlineWidth, height: 28, backgroundColor: colors.separator },
  inline: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  diet: { gap: 6 },
  sectionHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  stepper: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, backgroundColor: colors.fill, borderRadius: 999, padding: 3 },
  stepBtn: { width: 30, height: 30, borderRadius: 15, backgroundColor: colors.background, alignItems: 'center', justifyContent: 'center' },
  ingRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingVertical: spacing.md - 2 },
  ingSep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.separator },
  dot: { width: 9, height: 9, borderRadius: 5, borderWidth: 1.5 },
  step: { flexDirection: 'row', gap: spacing.lg, alignItems: 'flex-start' },
  stepNum: { width: 26, color: colors.sage, fontVariant: ['tabular-nums'] },
  topBar: { position: 'absolute', left: spacing.lg, right: spacing.lg, flexDirection: 'row', justifyContent: 'space-between' },
});
