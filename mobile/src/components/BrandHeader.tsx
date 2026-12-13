import { StyleSheet, View } from 'react-native';
import Animated, { FadeIn } from 'react-native-reanimated';

import { colors, radii, spacing } from '@/theme';

import { Icon } from './Icon';
import { Text } from './Text';

/** Quiet brand mark + heading for authentication screens. */
export function BrandHeader({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <Animated.View entering={FadeIn.duration(350)} style={{ gap: spacing.xl }}>
      <View style={styles.brand}>
        <View style={styles.mark}><Icon ios="leaf" android="eco" size={17} color={colors.textInverse} /></View>
        <Text variant="headline" weight="600">SmartRecipe</Text>
      </View>
      <View style={{ gap: spacing.sm }}>
        <Text variant="largeTitle" accessibilityRole="header">{title}</Text>
        <Text variant="callout" tone="secondary">{subtitle}</Text>
      </View>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  brand: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm + 2 },
  mark: { width: 32, height: 32, borderRadius: radii.sm, backgroundColor: colors.accent, alignItems: 'center', justifyContent: 'center' },
});
