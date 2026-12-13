import { StyleSheet, View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';

import type { RecommendationItem } from '@/api/types';
import { colors, radii, spacing } from '@/theme';
import { formatMinutes } from '@/utils/format';

import { DietLabel, Tag } from './Badge';
import { Icon } from './Icon';
import { RecipeImage } from './RecipeImage';
import { ScoreBadge, ScoreDetails } from './ScoreBreakdown';
import { Text } from './Text';
import { Touchable } from './Touchable';

/** One recommendation: photo, name, time, concise reasons, missing summary; maths hidden in «Деталі оцінювання». */
export function RecommendationResult({ item, index, onPress, pantryKnown }: {
  item: RecommendationItem; index: number; onPress: () => void; pantryKnown: boolean;
}) {
  const generated = item.source === 'generated';
  // Older history snapshots predate `highlights`: fall back to the stored reason.
  const highlights = item.highlights ?? [];
  const reasons = highlights.filter((h) => !h.startsWith('Приготування'));
  const missing = item.missing_ingredients;
  return (
    <Animated.View entering={FadeInDown.delay(Math.min(index, 5) * 60).duration(320)} style={styles.card}>
      <Touchable feedback="scale" onPress={onPress} accessibilityLabel={`${item.name}. ${highlights.join('. ') || item.reason}`} style={{ gap: spacing.md }}>
        <View>
          <RecipeImage slug={item.slug} imageUrl={item.image_url} category={item.category} aspectRatio={16 / 10} radius={radii.lg} glyphSize={30} />
          <View style={styles.overlay}><ScoreBadge value={item.score.final} /></View>
        </View>
        <View style={{ gap: 4 }}>
          <View style={styles.tags}>
            {generated ? <Tag label="Ідея ШІ · не перевірено вручну" tone="accent" /> : null}
            <DietLabel status={item.diet.status} />
          </View>
          <Text variant="title3" numberOfLines={2}>{item.name}</Text>
          <Text variant="footnote">{[formatMinutes(item.total_time), item.category_label, item.difficulty_label].join(' · ')}</Text>
        </View>
      </Touchable>

      <View style={{ gap: spacing.xs + 2 }}>
        {reasons.map((h) => (
          <View key={h} style={styles.reason}>
            <Icon ios="checkmark" android="check" size={12} color={h.startsWith('Не містить') ? colors.textTertiary : colors.sage} />
            <Text variant="subhead" tone="secondary" style={{ flex: 1 }}>{h}</Text>
          </View>
        ))}
        {(item.reason_source === 'llm' || item.reason_source === 'ml' || !highlights.length) && item.reason ? (
          <Text variant="subhead" tone="primary" style={{ marginTop: 2 }}>{item.reason}</Text>
        ) : null}
        {pantryKnown && missing.length ? (
          <Text variant="footnote" tone="tertiary" numberOfLines={2}>Докупити: {missing.map((m) => m.toLowerCase()).join(', ')}</Text>
        ) : null}
        {item.adaptation_tips ? <Text variant="footnote" tone="secondary">Порада: {item.adaptation_tips}</Text> : null}
        {item.warnings.map((w) => (
          <Text key={w} variant="footnote" tone="warning">{w}</Text>
        ))}
      </View>
      <ScoreDetails score={item.score} rankingSource={item.ranking_source} factors={item.ml_factors} />
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.md, paddingBottom: spacing.sm, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.separator },
  overlay: { position: 'absolute', top: spacing.sm + 2, right: spacing.sm + 2 },
  tags: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, flexWrap: 'wrap' },
  reason: { flexDirection: 'row', gap: spacing.sm, alignItems: 'center' },
});
