import { useState } from 'react';
import { LayoutAnimation, StyleSheet, View } from 'react-native';

import type { RecommendationItem } from '@/api/types';
import { colors, spacing } from '@/theme';

import { Icon } from './Icon';
import { Text } from './Text';
import { Touchable } from './Touchable';

/** Compact score badge (only shown when useful). */
export function ScoreBadge({ value }: { value: number }) {
  return (
    <View style={styles.badge} accessibilityLabel={`Оцінка відповідності ${Math.round(value)} зі 100`}>
      <Text variant="caption" weight="700" style={{ color: colors.accent }}>{Math.round(value)}</Text>
    </View>
  );
}

/**
 * «Деталі оцінювання» — collapsed by default. Exposes the exact backend maths for academic demos:
 * value × normalised weight = contribution, only for components that apply to this request.
 */
export function ScoreDetails({ score, rankingSource, factors }: {
  score: RecommendationItem['score']; rankingSource?: RecommendationItem['ranking_source']; factors?: RecommendationItem['ml_factors'];
}) {
  const [open, setOpen] = useState(false);
  const used = score.components.filter((c) => c.applicable !== false);
  const skipped = score.components.filter((c) => c.applicable === false);
  return (
    <View>
      <Touchable
        accessibilityState={{ expanded: open }}
        accessibilityLabel="Деталі оцінювання"
        onPress={() => { LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut); setOpen((o) => !o); }}
        style={styles.header}>
        <Text variant="footnote" weight="500" tone="secondary" style={{ flex: 1 }}>Деталі оцінювання</Text>
        <Icon ios={open ? 'chevron.up' : 'chevron.down'} android={open ? 'expand_less' : 'expand_more'} size={12} color={colors.textTertiary} />
      </Touchable>
      {open ? (
        <View style={styles.body}>
          {used.map((c) => (
            <View key={c.key} style={{ gap: 2 }}>
              <View style={styles.line}>
                <Text variant="footnote" tone="primary" style={{ flex: 1 }}>{c.label}</Text>
                <Text variant="caption" style={styles.mono}>
                  {Math.round(c.value * 100)}% × {Math.round(c.weight * 100)}% = {c.contribution.toFixed(1)}
                </Text>
              </View>
              <Text variant="caption" tone="tertiary">{c.explanation}</Text>
            </View>
          ))}
          <View style={[styles.line, styles.total]}>
            <Text variant="footnote" weight="600" tone="primary" style={{ flex: 1 }}>Базова оцінка</Text>
            <Text variant="footnote" weight="600" tone="primary" style={styles.mono}>{score.deterministic.toFixed(1)}</Text>
          </View>
          {score.llm_rank && rankingSource === 'ml' ? (
            <Text variant="caption" tone="tertiary">
              Позиція ML-моделі №{score.llm_rank}{score.model != null ? ` (прогноз ${score.model.toFixed(2)} з 3)` : ''}. Підсумок поєднує базову оцінку з позицією від моделі = {score.final.toFixed(1)}.
            </Text>
          ) : score.llm_rank ? (
            <Text variant="caption" tone="tertiary">
              {rankingSource === 'demo' ? 'Демо-ранг' : 'Ранг ШІ'} №{score.llm_rank}. Підсумок: 75% базової оцінки + 25% позиції від ШІ = {score.final.toFixed(1)}.
            </Text>
          ) : null}
          {factors?.length ? (
            <View style={{ gap: 4 }}>
              <Text variant="footnote" weight="600" tone="primary">Внесок ознак у ML-оцінку</Text>
              {factors.map((f) => (
                <View key={f.feature} style={styles.line}>
                  <Text variant="caption" tone="secondary" style={{ flex: 1 }}>{f.label}</Text>
                  <Text variant="caption" style={[styles.mono, { color: f.contribution >= 0 ? colors.accent : colors.warning }]}>
                    {f.contribution >= 0 ? '+' : '−'}{Math.abs(f.contribution).toFixed(2)}
                  </Text>
                </View>
              ))}
            </View>
          ) : null}
          {skipped.length ? (
            <Text variant="caption" tone="tertiary">Не враховано: {skipped.map((c) => c.label.toLowerCase()).join(', ')} — немає даних для цього запиту.</Text>
          ) : null}
          <Text variant="caption" tone="tertiary">Дієтичні обмеження — жорстка умова відбору, а не частина оцінки.</Text>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  badge: { minWidth: 30, height: 22, paddingHorizontal: 6, borderRadius: 11, backgroundColor: colors.glass, alignItems: 'center', justifyContent: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingVertical: spacing.sm },
  body: { gap: spacing.md, paddingTop: spacing.xs, paddingBottom: spacing.sm },
  line: { flexDirection: 'row', alignItems: 'baseline', gap: spacing.sm },
  mono: { fontVariant: ['tabular-nums'] },
  total: { paddingTop: spacing.sm, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.separator },
});
