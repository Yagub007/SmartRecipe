import { zodResolver } from '@hookform/resolvers/zod';
import { router } from 'expo-router';
import { useRef, useState } from 'react';
import { Controller, useForm } from 'react-hook-form';
import { type TextInputInstance, View } from 'react-native';
import { z } from 'zod';

import { ApiError, isNetworkError } from '@/api/client';
import { useAuth } from '@/auth/AuthContext';
import { BrandHeader } from '@/components/BrandHeader';
import { Button } from '@/components/Button';
import { Input } from '@/components/Input';
import { Screen } from '@/components/Screen';
import { Notice } from '@/components/States';
import { Text } from '@/components/Text';
import { Touchable } from '@/components/Touchable';
import { spacing } from '@/theme';

const schema = z.object({
  email: z.string().trim().min(1, 'Вкажіть email.').email('Некоректна електронна адреса.'),
  password: z.string().min(1, 'Вкажіть пароль.'),
});
type Form = z.infer<typeof schema>;

export default function SignIn() {
  const { signIn } = useAuth();
  const [serverError, setServerError] = useState<{ text: string; network: boolean } | null>(null);
  const passwordRef = useRef<TextInputInstance>(null);
  const { control, handleSubmit, formState: { errors, isSubmitting } } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: { email: '', password: '' },
  });

  const onSubmit = handleSubmit(async (values) => {
    setServerError(null);
    try {
      await signIn(values.email.toLowerCase(), values.password);
    } catch (e) {
      setServerError({ text: e instanceof ApiError ? e.message : 'Не вдалося увійти.', network: isNetworkError(e) });
    }
  });

  return (
    <Screen tabRoot gap={spacing.xxxl} contentContainerStyle={{ paddingTop: spacing.huge }}>
      <BrandHeader title="Вітаємо знову" subtitle="Увійдіть, щоб готувати з того, що вже є на вашій кухні." />
      <View style={{ gap: spacing.lg }}>
        <Controller control={control} name="email" render={({ field }) => (
          <Input label="Email" placeholder="you@example.com" keyboardType="email-address" autoCapitalize="none"
            autoComplete="email" textContentType="username" returnKeyType="next" value={field.value}
            onChangeText={field.onChange} onBlur={field.onBlur} error={errors.email?.message}
            onSubmitEditing={() => passwordRef.current?.focus()} submitBehavior="submit" />
        )} />
        <Controller control={control} name="password" render={({ field }) => (
          <Input ref={passwordRef} label="Пароль" placeholder="Ваш пароль" secureTextEntry revealable autoComplete="current-password"
            textContentType="password" returnKeyType="go" value={field.value} onChangeText={field.onChange}
            onBlur={field.onBlur} error={errors.password?.message} onSubmitEditing={() => void onSubmit()} />
        )} />
        {serverError ? (
          <Notice tone={serverError.network ? 'neutral' : 'danger'} text={serverError.text}
            icon={serverError.network ? { ios: 'wifi.slash', android: 'wifi_off' } : undefined} />
        ) : null}
        <Button title="Увійти" size="lg" onPress={() => void onSubmit()} loading={isSubmitting} style={{ marginTop: spacing.xs }} />
      </View>
      <View style={{ flexDirection: 'row', justifyContent: 'center', gap: spacing.xs }}>
        <Text variant="subhead" tone="secondary">Ще немає акаунта?</Text>
        <Touchable onPress={() => router.push('/sign-up')} hitSlop={10} accessibilityRole="link" accessibilityLabel="Зареєструватися">
          <Text variant="subhead" tone="accent" weight="600">Зареєструватися</Text>
        </Touchable>
      </View>
    </Screen>
  );
}
