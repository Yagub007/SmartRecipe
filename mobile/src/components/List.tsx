import { Children, Fragment, isValidElement } from 'react';
import { StyleSheet, Switch, View } from 'react-native';

import { colors, radii, spacing } from '@/theme';

import { Icon } from './Icon';
import { Text } from './Text';
import { haptic, Touchable } from './Touchable';

/** Section header used above lists and content blocks. */
export function SectionHeader({ title, action, onAction }: { title: string; action?: string; onAction?: () => void }) {
  return (
    <View style={styles.sectionHeader}>
      <Text variant="title3" accessibilityRole="header">{title}</Text>
      {action && onAction ? (
        <Touchable onPress={onAction} hitSlop={12} accessibilityLabel={action}>
          <Text variant="subhead" tone="accent" weight="500">{action}</Text>
        </Touchable>
      ) : null}
    </View>
  );
}

/** Inset grouped list (iOS Settings style): one quiet container, hairline separators, optional caption header/footer. */
export function ListGroup({ header, footer, children }: { header?: string; footer?: string; children: React.ReactNode }) {
  const items = Children.toArray(children).filter(isValidElement);
  return (
    <View style={{ gap: spacing.sm - 2 }}>
      {header ? <Text variant="overline" style={styles.groupHeader}>{header}</Text> : null}
      <View style={styles.group}>
        {items.map((child, i) => (
          <Fragment key={child.key ?? i}>
            {i > 0 ? <View style={styles.separator} /> : null}
            {child}
          </Fragment>
        ))}
      </View>
      {footer ? <Text variant="footnote" tone="secondary" style={styles.groupFooter}>{footer}</Text> : null}
    </View>
  );
}

type Accessory = 'chevron' | 'check' | 'none';

export interface ListRowProps {
  title: string;
  subtitle?: string | null;
  value?: string | null;
  icon?: { ios: string; android: string };
  accessory?: Accessory;
  checked?: boolean;
  onPress?: () => void;
  onLongPress?: () => void;
  destructive?: boolean;
  centered?: boolean;
  right?: React.ReactNode;
  switchValue?: boolean;
  onSwitch?: (v: boolean) => void;
  switchDisabled?: boolean;
  accessibilityHint?: string;
  titleTone?: 'primary' | 'secondary';
}

export function ListRow({
  title, subtitle, value, icon, accessory = 'none', checked, onPress, onLongPress, destructive, centered, right,
  switchValue, onSwitch, switchDisabled, accessibilityHint, titleTone = 'primary',
}: ListRowProps) {
  const isSwitch = onSwitch !== undefined;
  const content = (
    <View style={[styles.row, centered && { justifyContent: 'center' }]}>
      {icon ? <Icon ios={icon.ios} android={icon.android} size={19} color={destructive ? colors.danger : colors.accent} /> : null}
      <View style={[styles.rowText, centered && { flex: 0 }]}>
        <Text variant="body" tone={destructive ? 'danger' : titleTone} numberOfLines={2}>{title}</Text>
        {subtitle ? <Text variant="footnote" tone="secondary" numberOfLines={3}>{subtitle}</Text> : null}
      </View>
      {value ? <Text variant="body" tone="secondary" numberOfLines={1} style={styles.value}>{value}</Text> : null}
      {right}
      {isSwitch ? (
        <Switch value={!!switchValue} onValueChange={(v) => { haptic('selection'); onSwitch?.(v); }} disabled={switchDisabled}
          trackColor={{ true: colors.accent, false: colors.separator }} accessibilityLabel={title} />
      ) : null}
      {accessory === 'chevron' ? <Icon ios="chevron.right" android="chevron_right" size={13} color={colors.textTertiary} /> : null}
      {accessory === 'check' ? (
        <View style={styles.checkSlot}>{checked ? <Icon ios="checkmark" android="check" size={16} color={colors.accent} /> : null}</View>
      ) : null}
    </View>
  );
  if (!onPress && !onLongPress) return content;
  return (
    <Touchable feedback="highlight" onPress={onPress} onLongPress={onLongPress} accessibilityHint={accessibilityHint}
      accessibilityRole={accessory === 'check' ? 'checkbox' : 'button'}
      accessibilityState={accessory === 'check' ? { checked: !!checked } : undefined}
      accessibilityLabel={[title, subtitle, value].filter(Boolean).join(', ')}>
      {content}
    </Touchable>
  );
}

const styles = StyleSheet.create({
  sectionHeader: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: spacing.md },
  groupHeader: { paddingHorizontal: spacing.lg },
  groupFooter: { paddingHorizontal: spacing.lg },
  group: { backgroundColor: colors.surface, borderRadius: radii.md, overflow: 'hidden' },
  separator: { height: StyleSheet.hairlineWidth, backgroundColor: colors.separator, marginLeft: spacing.lg },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, minHeight: 50, paddingHorizontal: spacing.lg, paddingVertical: spacing.md - 1 },
  rowText: { flex: 1, gap: 2 },
  value: { maxWidth: '45%', textAlign: 'right' },
  checkSlot: { width: 18, alignItems: 'center' },
});
