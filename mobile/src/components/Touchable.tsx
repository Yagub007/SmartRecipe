import * as Haptics from 'expo-haptics';
import { Platform, Pressable, type PressableProps, type StyleProp, type ViewStyle } from 'react-native';

export function haptic(kind: 'light' | 'selection' | 'success' = 'light') {
  if (Platform.OS !== 'ios') return;
  if (kind === 'selection') void Haptics.selectionAsync();
  else if (kind === 'success') void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
  else void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
}

interface TouchableProps extends Omit<PressableProps, 'style'> {
  style?: StyleProp<ViewStyle>;
  /** Visual feedback: dim (default) or a gentle scale for cards. */
  feedback?: 'dim' | 'scale' | 'highlight';
  hapticFeedback?: 'light' | 'selection' | 'success';
}

/** Pressable with consistent, restrained press feedback. */
export function Touchable({ style, feedback = 'dim', hapticFeedback, onPress, accessibilityRole = 'button', ...rest }: TouchableProps) {
  return (
    <Pressable
      accessibilityRole={accessibilityRole}
      onPress={(e) => {
        if (hapticFeedback) haptic(hapticFeedback);
        onPress?.(e);
      }}
      style={({ pressed }) => [
        style,
        pressed && feedback === 'dim' && { opacity: 0.55 },
        pressed && feedback === 'scale' && { opacity: 0.92, transform: [{ scale: 0.985 }] },
        pressed && feedback === 'highlight' && { backgroundColor: 'rgba(24,35,29,0.05)' },
      ]}
      {...rest}
    />
  );
}
