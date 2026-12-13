import { forwardRef, useState } from 'react';
import { Platform, StyleSheet, TextInput, type TextInputInstance, type TextInputProps, View } from 'react-native';

import { colors, radii, spacing } from '@/theme';

import { Icon } from './Icon';
import { Text } from './Text';
import { Touchable } from './Touchable';

interface InputProps extends TextInputProps {
  label?: string;
  error?: string;
  hint?: string;
  leftIcon?: { ios: string; android: string };
  right?: React.ReactNode;
  /** Adds a show/hide toggle for password fields. */
  revealable?: boolean;
}

/** Form field: label above, quiet filled container, inline error. */
export const Input = forwardRef<TextInputInstance, InputProps>(function Input(
  { label, error, hint, leftIcon, right, revealable, secureTextEntry, style, onFocus, onBlur, multiline, ...rest }, ref,
) {
  const [focused, setFocused] = useState(false);
  const [hidden, setHidden] = useState(true);
  return (
    <View style={styles.wrap}>
      {label ? <Text variant="footnote" weight="500" tone="primary">{label}</Text> : null}
      <View style={[styles.field, multiline && styles.multiline, focused && styles.focused, !!error && styles.errorBorder]}>
        {leftIcon ? <Icon ios={leftIcon.ios} android={leftIcon.android} size={16} color={colors.textTertiary} /> : null}
        <TextInput
          ref={ref}
          placeholderTextColor={colors.textTertiary}
          selectionColor={colors.accent}
          cursorColor={colors.accent}
          accessibilityLabel={label ?? rest.placeholder}
          secureTextEntry={secureTextEntry && (!revealable || hidden)}
          multiline={multiline}
          maxFontSizeMultiplier={1.5}
          onFocus={(e) => { setFocused(true); onFocus?.(e); }}
          onBlur={(e) => { setFocused(false); onBlur?.(e); }}
          style={[styles.input, multiline && { textAlignVertical: 'top' }, style]}
          {...rest}
        />
        {revealable && secureTextEntry ? (
          <Touchable onPress={() => setHidden((h) => !h)} hitSlop={12} accessibilityLabel={hidden ? 'Показати пароль' : 'Сховати пароль'}>
            <Icon ios={hidden ? 'eye' : 'eye.slash'} android={hidden ? 'visibility' : 'visibility_off'} size={18} color={colors.textTertiary} />
          </Touchable>
        ) : null}
        {right}
      </View>
      {error ? (
        <Text variant="footnote" tone="danger" accessibilityLiveRegion="polite">{error}</Text>
      ) : hint ? (
        <Text variant="footnote" tone="tertiary">{hint}</Text>
      ) : null}
    </View>
  );
});

/** iOS-style search field. */
export function SearchField({ value, onChangeText, placeholder = 'Пошук', onSubmitEditing, autoFocus }: {
  value: string; onChangeText: (t: string) => void; placeholder?: string; onSubmitEditing?: () => void; autoFocus?: boolean;
}) {
  return (
    <View style={styles.search}>
      <Icon ios="magnifyingglass" android="search" size={15} color={colors.textTertiary} />
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={colors.textTertiary}
        selectionColor={colors.accent}
        returnKeyType="search"
        autoCorrect={false}
        autoFocus={autoFocus}
        clearButtonMode="while-editing"
        onSubmitEditing={onSubmitEditing}
        accessibilityLabel={placeholder}
        maxFontSizeMultiplier={1.4}
        style={styles.searchInput}
      />
      {Platform.OS !== 'ios' && value ? (
        <Touchable onPress={() => onChangeText('')} accessibilityLabel="Очистити" hitSlop={10}>
          <Icon ios="xmark.circle.fill" android="cancel" size={16} color={colors.textTertiary} />
        </Touchable>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs + 2 },
  field: {
    flexDirection: 'row', alignItems: 'center', gap: spacing.sm, minHeight: 50, paddingHorizontal: spacing.md + 2,
    borderRadius: radii.md, borderWidth: 1, borderColor: 'transparent', backgroundColor: colors.fill,
  },
  multiline: { alignItems: 'flex-start', paddingVertical: spacing.sm },
  focused: { borderColor: colors.sage, backgroundColor: colors.background },
  errorBorder: { borderColor: colors.danger },
  input: { flex: 1, fontSize: 17, color: colors.text, paddingVertical: spacing.md },
  search: {
    flexDirection: 'row', alignItems: 'center', gap: spacing.sm, height: 40, paddingHorizontal: spacing.md - 2,
    borderRadius: radii.sm, backgroundColor: colors.fill,
  },
  searchInput: { flex: 1, fontSize: 17, color: colors.text, paddingVertical: 0 },
});
