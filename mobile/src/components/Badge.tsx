import { StyleSheet, View } from 'react-native';

import type { DietStatus } from '@/api/types';
import { colors, spacing } from '@/theme';

import { Icon } from './Icon';
import { Text } from './Text';

/**
 * Four clearly different dietary states (replaces the ambiguous "Без обмежень").
 * Short labels for compact cards; the API's full label is used on the recipe screen.
 */
export const dietMeta: Record<DietStatus, { short: string; color: string; ios: string; android: string }> = {
  compatible: { short: 'Відповідає обмеженням', color: colors.success, ios: 'checkmark.shield', android: 'verified_user' },
  unverified: { short: 'Не вдалося перевірити', color: colors.warning, ios: 'questionmark.circle', android: 'help_outline' },
  incompatible: { short: 'Містить виключене', color: colors.danger, ios: 'xmark.octagon', android: 'block' },
  no_restrictions: { short: 'Обмеження не вказані', color: colors.textTertiary, ios: 'circle.dashed', android: 'radio_button_unchecked' },
};

/** Inline diet label. On cards we hide it when the user has no restrictions (nothing to say). */
export function DietLabel({ status, hideWhenNone = true }: { status: DietStatus; hideWhenNone?: boolean }) {
  if (hideWhenNone && status === 'no_restrictions') return null;
  const d = dietMeta[status];
  return (
    <View style={styles.row} accessibilityLabel={d.short}>
      <Icon ios={d.ios} android={d.android} size={12} color={d.color} />
      <Text variant="caption" style={{ color: d.color }} numberOfLines={1}>{d.short}</Text>
    </View>
  );
}

/** Small neutral tag (e.g. "Ідея ШІ"). */
export function Tag({ label, tone = 'neutral' }: { label: string; tone?: 'neutral' | 'accent' }) {
  return (
    <View style={[styles.tag, { backgroundColor: tone === 'accent' ? colors.sageSurface : colors.fill }]}>
      <Text variant="caption" weight="600" style={{ color: tone === 'accent' ? colors.accent : colors.textSecondary }}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  tag: { alignSelf: 'flex-start', paddingHorizontal: spacing.sm, paddingVertical: 3, borderRadius: 6 },
});
