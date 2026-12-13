import { SymbolView, type SymbolViewProps } from 'expo-symbols';
import type { ColorValue } from 'react-native';

import { colors } from '@/theme';

type IOSName = Extract<SymbolViewProps['name'], string>;
type AndroidName = Exclude<SymbolViewProps['name'], string>['android'];

export interface IconProps {
  ios: IOSName | string;
  android?: AndroidName | string;
  size?: number;
  color?: ColorValue;
}

/** SF Symbols on iOS, Material Symbols on Android/web. */
export function Icon({ ios, android = 'circle', size = 20, color = colors.text }: IconProps) {
  return (
    <SymbolView
      name={{ ios: ios as IOSName, android: android as AndroidName, web: android as AndroidName }}
      size={size}
      tintColor={color}
      resizeMode="scaleAspectFit"
      style={{ width: size, height: size }}
    />
  );
}
