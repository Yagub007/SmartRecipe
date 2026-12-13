import { Image } from 'expo-image';
import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';

import { recipePhotos } from '@/media/recipePhotos';
import { categoryGlyph, colors } from '@/theme';

import { Icon } from './Icon';

/**
 * Recipe photo strategy (deterministic, never a photo of another dish):
 *  1. bundled, licensed photo mapped by recipe slug  → works offline, instant;
 *  2. otherwise the recipe's own `image_url` (memory+disk cached, soft placeholder while loading);
 *  3. otherwise a quiet fallback: soft fill + thin category glyph (no loud colour cards).
 * The container fixes the aspect ratio so layouts never jump or break.
 */
export function RecipeImage({ slug, imageUrl, category, aspectRatio = 4 / 3, radius = 14, style, glyphSize = 26 }: {
  slug?: string | null; imageUrl?: string | null; category: string; aspectRatio?: number; radius?: number;
  style?: StyleProp<ViewStyle>; glyphSize?: number;
}) {
  const bundled = slug ? recipePhotos[slug] : undefined;
  const glyph = categoryGlyph[category] ?? categoryGlyph.main;
  return (
    <View style={[styles.box, { aspectRatio, borderRadius: radius }, style]} accessibilityIgnoresInvertColors>
      {bundled || imageUrl ? (
        <Image
          source={bundled ?? { uri: imageUrl! }}
          style={StyleSheet.absoluteFill}
          contentFit="cover"
          transition={bundled ? 0 : 180}
          cachePolicy="memory-disk"
          recyclingKey={slug ?? imageUrl ?? undefined}
          accessible={false}
        />
      ) : (
        <View style={styles.fallback}>
          <Icon ios={glyph.ios} android={glyph.android} size={glyphSize} color={colors.sage} />
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { overflow: 'hidden', backgroundColor: colors.fill, width: '100%' },
  fallback: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, alignItems: 'center', justifyContent: 'center' },
});
