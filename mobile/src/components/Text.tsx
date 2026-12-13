import { Text as RNText, type TextProps } from 'react-native';

import { colors, type as typography, type TypeVariant } from '@/theme';

export type TextTone = 'primary' | 'secondary' | 'tertiary' | 'accent' | 'danger' | 'warning' | 'inverse';

const toneColor: Record<TextTone, string> = {
  primary: colors.text,
  secondary: colors.textSecondary,
  tertiary: colors.textTertiary,
  accent: colors.accent,
  danger: colors.danger,
  warning: colors.warning,
  inverse: colors.textInverse,
};

export interface AppTextProps extends TextProps {
  variant?: TypeVariant;
  tone?: TextTone;
  weight?: '400' | '500' | '600' | '700';
}

/** Typography primitive: every text in the app goes through the shared type scale. Dynamic Type is respected (capped). */
export function Text({ variant = 'body', tone, weight, style, maxFontSizeMultiplier = 1.6, ...rest }: AppTextProps) {
  return (
    <RNText
      maxFontSizeMultiplier={maxFontSizeMultiplier}
      {...rest}
      style={[typography[variant], tone && { color: toneColor[tone] }, weight && { fontWeight: weight }, style]}
    />
  );
}
