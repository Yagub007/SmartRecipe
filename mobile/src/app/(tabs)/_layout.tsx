import { NativeTabs } from 'expo-router/native-tabs';

import { colors } from '@/theme';

/** Native UITabBar (iOS) / Material bar (Android). Tab screens rely on automatic content insets, so content never sits under the bar. */
export default function TabsLayout() {
  return (
    <NativeTabs
      tintColor={colors.accent}
      backgroundColor={colors.background}
      iconColor={{ default: colors.textTertiary, selected: colors.accent }}
      labelStyle={{ default: { color: colors.textTertiary }, selected: { color: colors.accent } }}
      indicatorColor={colors.sageSurface}>
      <NativeTabs.Trigger name="index">
        <NativeTabs.Trigger.Label>Головна</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon sf={{ default: 'house', selected: 'house.fill' }} md="home" />
      </NativeTabs.Trigger>
      <NativeTabs.Trigger name="kitchen">
        <NativeTabs.Trigger.Label>Кухня</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon sf={{ default: 'refrigerator', selected: 'refrigerator.fill' }} md="kitchen" />
      </NativeTabs.Trigger>
      <NativeTabs.Trigger name="recommend">
        <NativeTabs.Trigger.Label>Підбір</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon sf={{ default: 'sparkles', selected: 'sparkles' }} md="auto_awesome" />
      </NativeTabs.Trigger>
      <NativeTabs.Trigger name="favorites">
        <NativeTabs.Trigger.Label>Збережені</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon sf={{ default: 'heart', selected: 'heart.fill' }} md="favorite" />
      </NativeTabs.Trigger>
      <NativeTabs.Trigger name="profile">
        <NativeTabs.Trigger.Label>Профіль</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon sf={{ default: 'person.crop.circle', selected: 'person.crop.circle.fill' }} md="account_circle" />
      </NativeTabs.Trigger>
    </NativeTabs>
  );
}
