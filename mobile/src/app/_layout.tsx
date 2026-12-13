import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useState } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { ApiError } from '@/api/client';
import { AuthProvider, useAuth } from '@/auth/AuthContext';
import { colors } from '@/theme';

SplashScreen.preventAutoHideAsync();

function RootNavigator() {
  const { status } = useAuth();
  useEffect(() => {
    if (status !== 'loading') void SplashScreen.hideAsync();
  }, [status]);
  if (status === 'loading') return null;
  const authed = status === 'authenticated';

  return (
    <Stack
      screenOptions={{
        headerTintColor: colors.accent,
        headerTitleStyle: { color: colors.text, fontWeight: '600' },
        headerLargeTitleStyle: { color: colors.text, fontWeight: '700' },
        headerStyle: { backgroundColor: colors.background },
        headerLargeStyle: { backgroundColor: colors.background },
        headerShadowVisible: false,
        headerLargeTitleShadowVisible: false,
        headerBackButtonDisplayMode: 'minimal',
        contentStyle: { backgroundColor: colors.background },
      }}>
      <Stack.Protected guard={authed}>
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        {/* Full-bleed photo screens draw their own floating back button; the swipe-back gesture still works. */}
        <Stack.Screen name="recipe/[id]" options={{ headerShown: false }} />
        <Stack.Screen name="generated/[id]" options={{ headerShown: false }} />
        <Stack.Screen name="recipes" options={{ title: 'Рецепти', headerLargeTitle: true }} />
        <Stack.Screen name="shopping-list" options={{ title: 'Список покупок', headerLargeTitle: true }} />
        <Stack.Screen name="history" options={{ title: 'Історія рекомендацій', headerLargeTitle: true }} />
        <Stack.Screen name="meal-plan" options={{ title: 'План харчування', headerLargeTitle: true }} />
        <Stack.Screen name="meal-plan-shopping" options={{ title: 'Покупки на тиждень' }} />
        <Stack.Screen name="ml-analytics" options={{ title: 'Аналітика ML', headerLargeTitle: true }} />
        <Stack.Screen name="plan-add" options={{ presentation: 'modal', title: 'Додати до плану' }} />
        <Stack.Screen name="pantry-item" options={{ presentation: 'modal', title: 'Продукт' }} />
        <Stack.Screen name="exclusions" options={{ presentation: 'modal', title: 'Виключені інгредієнти' }} />
      </Stack.Protected>
      <Stack.Protected guard={!authed}>
        <Stack.Screen name="(auth)" options={{ headerShown: false }} />
      </Stack.Protected>
    </Stack>
  );
}

export default function RootLayout() {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            retry: (count, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
          },
          mutations: { retry: false },
        },
      }),
  );
  return (
    <SafeAreaProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <StatusBar style="dark" />
          <RootNavigator />
        </AuthProvider>
      </QueryClientProvider>
    </SafeAreaProvider>
  );
}
