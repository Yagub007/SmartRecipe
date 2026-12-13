import { ActivityIndicator, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';

import { colors, radii, spacing } from '@/theme';

import { Icon, type IconProps } from './Icon';
import { Text } from './Text';
import { Touchable } from './Touchable';

type Variant = 'primary' | 'secondary' | 'plain' | 'destructive';

interface ButtonProps {
  title: string;
  onPress?: () => void;
  variant?: Variant;
  size?: 'lg' | 'md' | 'sm';
  loading?: boolean;
  disabled?: boolean;
  icon?: Omit<IconProps, 'color' | 'size'>;
  style?: StyleProp<ViewStyle>;
  accessibilityHint?: string;
  fullWidth?: boolean;
}

const palette: Record<Variant, { bg: string; fg: string }> = {
  primary: { bg: colors.accent, fg: colors.textInverse },
  secondary: { bg: colors.sageSurface, fg: colors.accent },
  plain: { bg: 'transparent', fg: colors.accent },
  destructive: { bg: 'transparent', fg: colors.danger },
};

export function Button({ title, onPress, variant = 'primary', size = 'md', loading, disabled, icon, style, accessibilityHint, fullWidth = true }: ButtonProps) {
  const p = palette[variant];
  const height = size === 'lg' ? 52 : size === 'md' ? 46 : 36;
  const inactive = disabled || loading;
  return (
    <Touchable
      accessibilityLabel={title}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: !!inactive, busy: !!loading }}
      disabled={inactive}
      onPress={onPress}
      hapticFeedback={variant === 'primary' ? 'light' : undefined}
      style={[
        styles.base,
        { height, backgroundColor: p.bg, opacity: disabled ? 0.4 : 1 },
        size === 'sm' && { paddingHorizontal: spacing.md, borderRadius: radii.sm },
        variant === 'plain' || variant === 'destructive' ? { paddingHorizontal: 0 } : null,
        !fullWidth && { alignSelf: 'flex-start' },
        style,
      ]}>
      {loading ? (
        <ActivityIndicator color={p.fg} />
      ) : (
        <View style={styles.row}>
          {icon ? <Icon {...icon} size={size === 'sm' ? 14 : 17} color={p.fg} /> : null}
          <Text variant={size === 'sm' ? 'subhead' : 'headline'} weight="600" style={{ color: p.fg }} numberOfLines={1}>
            {title}
          </Text>
        </View>
      )}
    </Touchable>
  );
}

/** Circular icon-only button (44pt touch target). */
export function IconButton({ ios, android, onPress, label, tone = 'default', size = 36 }: {
  ios: string; android: string; onPress: () => void; label: string; tone?: 'default' | 'accent' | 'glass'; size?: number;
}) {
  const bg = tone === 'accent' ? colors.accent : tone === 'glass' ? colors.glass : colors.surface;
  const fg = tone === 'accent' ? colors.textInverse : colors.accent;
  return (
    <Touchable onPress={onPress} accessibilityLabel={label} hitSlop={(44 - size) / 2 + 2}
      style={[styles.icon, { width: size, height: size, borderRadius: size / 2, backgroundColor: bg }]}>
      <Icon ios={ios} android={android} size={size * 0.46} color={fg} />
    </Touchable>
  );
}

const styles = StyleSheet.create({
  base: { borderRadius: radii.md, paddingHorizontal: spacing.xl, alignItems: 'center', justifyContent: 'center' },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  icon: { alignItems: 'center', justifyContent: 'center' },
});
