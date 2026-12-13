import { StyleSheet, View } from 'react-native';
import Animated, { FadeIn } from 'react-native-reanimated';

import type { RecipeCard as RecipeCardT, RecommendationItem } from '@/api/types';
import { colors, radii, spacing } from '@/theme';
import { availabilityText, formatMinutes } from '@/utils/format';

import { DietLabel, Tag } from './Badge';
import { RecipeImage } from './RecipeImage';
import { Text } from './Text';
import { Touchable } from './Touchable';

/** Editorial card for horizontal carousels: photo, title, one quiet metadata line. */
export function RecipeTile({ item, onPress, width = 220 }: { item: RecommendationItem; onPress: () => void; width?: number }) {
  const meta = [formatMinutes(item.total_time), availabilityText(item.availability)].filter(Boolean).join(' · ');
  return (
    <Animated.View entering={FadeIn.duration(250)} style={{ width }}>
      <Touchable feedback="scale" onPress={onPress} accessibilityLabel={`${item.name}. ${meta}`} style={{ gap: spacing.sm + 2 }}>
        <RecipeImage slug={item.slug} imageUrl={item.image_url} category={item.category} aspectRatio={4 / 3} radius={radii.lg} />
        <View style={{ gap: 3 }}>
          <Text variant="headline" numberOfLines={2}>{item.name}</Text>
          <Text variant="footnote" numberOfLines={1}>{meta}</Text>
        </View>
      </Touchable>
    </Animated.View>
  );
}

/** Compact row for catalog, favourites and search. */
export function RecipeRow({ item, onPress, right }: { item: RecipeCardT; onPress: () => void; right?: React.ReactNode }) {
  const meta = [item.category_label, formatMinutes(item.total_time), availabilityText(item.availability)].filter(Boolean).join(' · ');
  return (
    <Touchable feedback="highlight" onPress={onPress} accessibilityLabel={`${item.name}. ${meta}`} style={styles.row}>
      <RecipeImage slug={item.slug} imageUrl={item.image_url} category={item.category} aspectRatio={1} radius={radii.md}
        style={styles.thumb} glyphSize={20} />
      <View style={styles.rowText}>
        <Text variant="headline" numberOfLines={2}>{item.name}</Text>
        <Text variant="footnote" numberOfLines={1}>{meta}</Text>
        <View style={styles.tags}>
          <DietLabel status={item.diet.status} />
          {!item.is_verified ? <Tag label="Ідея ШІ" /> : null}
        </View>
      </View>
      {right}
    </Touchable>
  );
}

export function RowSeparator() {
  return <View style={styles.sep} />;
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md + 2, paddingVertical: spacing.sm + 2 },
  thumb: { width: 76 },
  rowText: { flex: 1, gap: 3 },
  tags: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, flexWrap: 'wrap' },
  sep: { height: StyleSheet.hairlineWidth, backgroundColor: colors.separator, marginLeft: 76 + spacing.md + 2 },
});
