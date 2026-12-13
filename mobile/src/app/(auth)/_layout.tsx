import { Stack } from 'expo-router';

import { colors } from '@/theme';

export const unstable_settings = { initialRouteName: 'sign-in' };

export default function AuthLayout() {
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: colors.background },
        headerTintColor: colors.accent,
        headerBackButtonDisplayMode: 'minimal',
      }}>
      <Stack.Screen name="sign-in" />
      {/* Opaque header (not transparent): the back button can no longer overlap the heading. */}
      <Stack.Screen name="sign-up" options={{ headerShown: true, title: '', headerShadowVisible: false, headerStyle: { backgroundColor: colors.background } }} />
    </Stack>
  );
}
