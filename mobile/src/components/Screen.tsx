import { KeyboardAvoidingView, Platform, RefreshControl, ScrollView, StyleSheet, type ScrollViewProps, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, spacing } from '@/theme';

import { Text } from './Text';

interface ScreenProps extends ScrollViewProps {
  refreshing?: boolean;
  onRefresh?: () => void;
  /** Large in-content title for tab screens (they have no native header). */
  title?: string;
  subtitle?: string;
  headerRight?: React.ReactNode;
  /** Fixed bottom bar — only for screens WITHOUT the tab bar (modals, pushed screens). */
  footer?: React.ReactNode;
  /** true for tab roots: the native tab bar handles insets on iOS; on Android we add the top inset. */
  tabRoot?: boolean;
  gap?: number;
}

/**
 * Scrollable page with consistent gutters and vertical rhythm.
 *
 * iOS: `contentInsetAdjustmentBehavior="automatic"` lets UIKit inset content below the status bar /
 * navigation bar and above the native tab bar, so nothing is ever hidden behind the tab bar and we do
 * NOT add the safe area a second time (the old layout did, which created a large gap above titles).
 */
export function Screen({
  children, refreshing, onRefresh, title, subtitle, headerRight, footer, tabRoot = false, gap = spacing.xxl,
  contentContainerStyle, ...rest
}: ScreenProps) {
  const insets = useSafeAreaInsets();
  const ios = Platform.OS === 'ios';
  return (
    <KeyboardAvoidingView style={styles.flex} behavior={ios ? 'padding' : undefined}>
      <ScrollView
        style={styles.flex}
        contentInsetAdjustmentBehavior="automatic"
        automaticallyAdjustKeyboardInsets={false}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode={ios ? 'interactive' : 'on-drag'}
        showsVerticalScrollIndicator
        refreshControl={onRefresh ? <RefreshControl refreshing={!!refreshing} onRefresh={onRefresh} tintColor={colors.textTertiary} /> : undefined}
        contentContainerStyle={[
          styles.content,
          { gap },
          !ios && tabRoot && { paddingTop: insets.top + spacing.md },
          { paddingBottom: footer ? 112 + insets.bottom : spacing.huge },
          contentContainerStyle,
        ]}
        {...rest}>
        {title ? (
          <View style={styles.titleRow}>
            <View style={{ flex: 1, gap: spacing.xxs }}>
              <Text variant="largeTitle" accessibilityRole="header">{title}</Text>
              {subtitle ? <Text variant="subhead" tone="secondary">{subtitle}</Text> : null}
            </View>
            {headerRight ? <View style={styles.headerRight}>{headerRight}</View> : null}
          </View>
        ) : null}
        {children}
      </ScrollView>
      {footer ? <View style={[styles.footer, { paddingBottom: Math.max(insets.bottom, spacing.lg) }]}>{footer}</View> : null}
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.background },
  content: { paddingHorizontal: spacing.gutter, paddingTop: spacing.sm },
  titleRow: { flexDirection: 'row', alignItems: 'flex-end', gap: spacing.md, marginBottom: -spacing.sm },
  headerRight: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingBottom: 2 },
  footer: {
    position: 'absolute', left: 0, right: 0, bottom: 0, paddingHorizontal: spacing.gutter, paddingTop: spacing.md,
    backgroundColor: colors.glass, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border,
  },
});
