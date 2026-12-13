import { ScrollView, StyleSheet, View } from 'react-native';

import { colors, radii, spacing } from '@/theme';

import { Text } from './Text';
import { haptic, Touchable } from './Touchable';

/** Restrained filter pill: outline when idle, solid accent when selected. */
export function Pill({ label, selected, onPress, count }: { label: string; selected?: boolean; onPress?: () => void; count?: number }) {
  return (
    <Touchable
      onPress={() => { haptic('selection'); onPress?.(); }}
      accessibilityState={{ selected: !!selected }}
      accessibilityLabel={label}
      style={[styles.pill, selected ? styles.selected : styles.idle]}>
      <Text variant="subhead" weight={selected ? '600' : '500'} style={{ color: selected ? colors.textInverse : colors.text }} numberOfLines={1}>
        {label}
      </Text>
      {count != null ? <Text variant="footnote" style={{ color: selected ? 'rgba(255,255,255,0.7)' : colors.textTertiary }}>{count}</Text> : null}
    </Touchable>
  );
}

/** Horizontally scrolling single-line row of pills that bleeds to the screen edges (no wrapping clutter). */
export function PillRow({ children }: { children: React.ReactNode }) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.bleed} contentContainerStyle={styles.row}
      keyboardShouldPersistTaps="handled">
      {children}
    </ScrollView>
  );
}

/** iOS-style segmented control. */
export function Segmented<T extends string | number | null>({ options, value, onChange, label }: {
  options: { value: T; label: string }[]; value: T; onChange: (v: T) => void; label?: string;
}) {
  return (
    <View style={styles.segment} accessibilityRole="radiogroup" accessibilityLabel={label}>
      {options.map((o) => {
        const active = o.value === value;
        return (
          <Touchable key={String(o.value)} feedback="highlight" onPress={() => { haptic('selection'); onChange(o.value); }}
            accessibilityRole="radio" accessibilityState={{ checked: active }} accessibilityLabel={o.label}
            style={[styles.segItem, active && styles.segActive]}>
            <Text variant="footnote" weight={active ? '600' : '500'} tone={active ? 'primary' : 'secondary'} numberOfLines={1}>{o.label}</Text>
          </Touchable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  pill: { flexDirection: 'row', alignItems: 'center', gap: 6, height: 34, paddingHorizontal: spacing.md + 2, borderRadius: radii.pill, borderWidth: 1 },
  idle: { backgroundColor: colors.background, borderColor: colors.border },
  selected: { backgroundColor: colors.accent, borderColor: colors.accent },
  bleed: { marginHorizontal: -spacing.gutter, flexGrow: 0 },
  row: { paddingHorizontal: spacing.gutter, gap: spacing.sm },
  segment: { flexDirection: 'row', backgroundColor: colors.fill, borderRadius: radii.sm, padding: 2 },
  segItem: { flex: 1, height: 32, alignItems: 'center', justifyContent: 'center', borderRadius: radii.sm - 2, paddingHorizontal: 4 },
  segActive: {
    backgroundColor: colors.background,
    shadowColor: '#000', shadowOpacity: 0.08, shadowRadius: 3, shadowOffset: { width: 0, height: 1 }, elevation: 1,
  },
});
