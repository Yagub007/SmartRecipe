import { Platform, StyleSheet, type TextStyle, type ViewStyle } from 'react-native';

/**
 * SmartRecipe design tokens.
 * ~90% white / near-white surfaces, one deep-green accent, sage for quiet emphasis.
 * Food photography provides the colour; the UI stays restrained.
 */
export const colors = {
  // surfaces
  background: '#FFFFFF',
  surface: '#F8F9F7', // secondary background: grouped lists, quiet panels
  fill: '#F1F3F0', // input fields, image placeholders, segmented controls
  sageSurface: '#E9EDE8', // muted green surface for the one highlighted action
  border: '#EBEEEA',
  separator: '#E4E8E3',

  // text
  text: '#18231D',
  textSecondary: '#747D76',
  textTertiary: '#A4ABA5',
  textInverse: '#FFFFFF',

  // brand
  accent: '#18372A',
  accentPressed: '#0F261C',
  sage: '#9AAE9F',

  // semantic — used sparingly, only where the meaning requires it
  danger: '#A8432F',
  dangerSurface: '#F8EDEA',
  warning: '#8A6420',
  warningSurface: '#F7F2E6',
  success: '#2E6B4A',

  scrim: 'rgba(16, 24, 20, 0.36)',
  glass: 'rgba(255, 255, 255, 0.88)',
} as const;

/** 4-pt spacing scale. `gutter` is the single horizontal page margin. */
export const spacing = {
  xxs: 2,
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  xxxl: 32,
  huge: 44,
  gutter: 20,
} as const;

export const radii = { xs: 6, sm: 10, md: 12, lg: 16, xl: 20, pill: 999 } as const;

export const hairline = StyleSheet.hairlineWidth;

/** Native system font (SF Pro on iOS, Roboto on Android). Sizes follow the iOS Dynamic Type defaults. */
export const type = {
  largeTitle: { fontSize: 32, lineHeight: 38, fontWeight: '700', letterSpacing: -0.6, color: colors.text },
  title1: { fontSize: 26, lineHeight: 32, fontWeight: '700', letterSpacing: -0.4, color: colors.text },
  title2: { fontSize: 21, lineHeight: 26, fontWeight: '600', letterSpacing: -0.3, color: colors.text },
  title3: { fontSize: 19, lineHeight: 24, fontWeight: '600', letterSpacing: -0.2, color: colors.text },
  headline: { fontSize: 17, lineHeight: 22, fontWeight: '600', letterSpacing: -0.2, color: colors.text },
  body: { fontSize: 17, lineHeight: 24, fontWeight: '400', letterSpacing: -0.2, color: colors.text },
  callout: { fontSize: 16, lineHeight: 22, fontWeight: '400', letterSpacing: -0.15, color: colors.text },
  subhead: { fontSize: 15, lineHeight: 20, fontWeight: '400', letterSpacing: -0.1, color: colors.text },
  footnote: { fontSize: 13, lineHeight: 18, fontWeight: '400', color: colors.textSecondary },
  caption: { fontSize: 12, lineHeight: 16, fontWeight: '500', color: colors.textSecondary },
  overline: { fontSize: 12, lineHeight: 16, fontWeight: '600', letterSpacing: 0.6, color: colors.textSecondary, textTransform: 'uppercase' },
} satisfies Record<string, TextStyle>;

export type TypeVariant = keyof typeof type;

/** One soft elevation used only for floating controls over photos. Cards rely on whitespace, not shadow. */
export const elevation = {
  floating: Platform.select<ViewStyle>({
    ios: { shadowColor: '#0B1410', shadowOpacity: 0.12, shadowRadius: 10, shadowOffset: { width: 0, height: 3 } },
    default: { elevation: 3 },
  }),
} as const;

export const touch = { minSize: 44 } as const;

/** Minimal category glyphs for the image fallback (thin SF Symbols / Material Symbols). */
export const categoryGlyph: Record<string, { ios: string; android: string }> = {
  breakfast: { ios: 'cup.and.saucer', android: 'free_breakfast' },
  main: { ios: 'fork.knife', android: 'restaurant' },
  soup: { ios: 'flame', android: 'soup_kitchen' },
  salad: { ios: 'leaf', android: 'eco' },
  side: { ios: 'carrot', android: 'rice_bowl' },
  snack: { ios: 'takeoutbag.and.cup.and.straw', android: 'fastfood' },
  dessert: { ios: 'birthday.cake', android: 'cake' },
};
