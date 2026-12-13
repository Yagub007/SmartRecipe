import { ActivityIndicator, StyleSheet, View } from 'react-native';

import { colors, radii, spacing } from '@/theme';

import { Button } from './Button';
import { Icon } from './Icon';
import { Text } from './Text';

export function LoadingState({ label }: { label?: string }) {
  return (
    <View style={styles.loading} accessibilityLiveRegion="polite" accessibilityLabel={label ?? 'Завантаження'}>
      <ActivityIndicator color={colors.textTertiary} />
      {label ? <Text variant="footnote">{label}</Text> : null}
    </View>
  );
}

/** Compact empty state: no oversized illustrations, no excessive vertical space. */
export function EmptyState({ title, message, icon = { ios: 'tray', android: 'inbox' }, action }: {
  title: string; message?: string; icon?: { ios: string; android: string }; action?: { title: string; onPress: () => void };
}) {
  return (
    <View style={styles.empty}>
      <Icon ios={icon.ios} android={icon.android} size={28} color={colors.sage} />
      <View style={{ gap: spacing.xs, alignItems: 'center' }}>
        <Text variant="headline" style={{ textAlign: 'center' }}>{title}</Text>
        {message ? <Text variant="subhead" tone="secondary" style={styles.message}>{message}</Text> : null}
      </View>
      {action ? <Button title={action.title} onPress={action.onPress} variant="secondary" size="md" fullWidth={false} style={{ marginTop: spacing.sm }} /> : null}
    </View>
  );
}

export function ErrorState({ message, onRetry, title = 'Не вдалося завантажити' }: { message: string; onRetry?: () => void; title?: string }) {
  return (
    <View style={styles.empty} accessibilityLiveRegion="polite">
      <Icon ios="wifi.exclamationmark" android="cloud_off" size={26} color={colors.textTertiary} />
      <View style={{ gap: spacing.xs, alignItems: 'center' }}>
        <Text variant="headline" style={{ textAlign: 'center' }}>{title}</Text>
        <Text variant="subhead" tone="secondary" style={styles.message}>{message}</Text>
      </View>
      {onRetry ? <Button title="Спробувати ще раз" variant="plain" size="md" fullWidth={false} onPress={onRetry} /> : null}
    </View>
  );
}

/** Small inline notice (status, hints). `tone` only changes the icon colour and a faint surface. */
export function Notice({ text, tone = 'neutral', icon }: {
  text: string; tone?: 'neutral' | 'warning' | 'danger'; icon?: { ios: string; android: string };
}) {
  const bg = tone === 'warning' ? colors.warningSurface : tone === 'danger' ? colors.dangerSurface : colors.surface;
  const fg = tone === 'warning' ? colors.warning : tone === 'danger' ? colors.danger : colors.textSecondary;
  const ic = icon ?? (tone === 'neutral' ? { ios: 'info.circle', android: 'info' } : { ios: 'exclamationmark.circle', android: 'error_outline' });
  return (
    <View style={[styles.notice, { backgroundColor: bg }]} accessibilityRole="text">
      <Icon ios={ic.ios} android={ic.android} size={15} color={fg} />
      <Text variant="footnote" style={{ flex: 1, color: tone === 'neutral' ? colors.textSecondary : fg }}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  loading: { alignItems: 'center', justifyContent: 'center', paddingVertical: spacing.xxxl, gap: spacing.sm },
  empty: { alignItems: 'center', paddingVertical: spacing.xxxl, paddingHorizontal: spacing.lg, gap: spacing.md },
  message: { textAlign: 'center', maxWidth: 300 },
  notice: { flexDirection: 'row', gap: spacing.sm, alignItems: 'flex-start', paddingHorizontal: spacing.md, paddingVertical: spacing.sm + 2, borderRadius: radii.sm },
});
