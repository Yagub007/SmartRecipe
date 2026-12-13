import { zodResolver } from '@hookform/resolvers/zod';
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
import { spacing } from '@/theme';

const schema = z.object({
  name: z.string().trim().min(2, 'Імʼя має містити щонайменше 2 символи.').max(80, 'Імʼя занадто довге.'),
  email: z.string().trim().min(1, 'Вкажіть email.').email('Некоректна електронна адреса.'),
  password: z
    .string()
    .min(8, 'Пароль має містити щонайменше 8 символів.')
    .refine((v) => !/^\d+$/.test(v), 'Пароль не може складатися лише з цифр.'),
});
type Form = z.infer<typeof schema>;
type Field = keyof Form;

export default function SignUp() {
  const { signUp } = useAuth();
  const [serverError, setServerError] = useState<{ text: string; network: boolean } | null>(null);
  const emailRef = useRef<TextInputInstance>(null);
  const passwordRef = useRef<TextInputInstance>(null);
  const { control, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: { name: '', email: '', password: '' },
  });

  const onSubmit = handleSubmit(async (values) => {
    setServerError(null);
    try {
      await signUp(values.name, values.email.toLowerCase(), values.password);
    } catch (e) {
      if (e instanceof ApiError) {
        let mapped = false;
        (['name', 'email', 'password'] as Field[]).forEach((f) => {
          const msg = e.firstFieldError(f);
          if (msg) {
            setError(f, { message: msg });
            mapped = true;
          }
        });
        if (!mapped) setServerError({ text: e.message, network: isNetworkError(e) });
      } else {
        setServerError({ text: 'Не вдалося зареєструватися.', network: false });
      }
    }
  });

  return (
    <Screen gap={spacing.xxxl} contentContainerStyle={{ paddingTop: spacing.md }}>
      <BrandHeader title="Створіть акаунт" subtitle="Додайте продукти та обмеження — ми підберемо страви, які справді вам підходять." />
      <View style={{ gap: spacing.lg }}>
        <Controller control={control} name="name" render={({ field }) => (
          <Input label="Імʼя" placeholder="Як до вас звертатися?" autoComplete="name" textContentType="name"
            returnKeyType="next" value={field.value} onChangeText={field.onChange} onBlur={field.onBlur}
            error={errors.name?.message} onSubmitEditing={() => emailRef.current?.focus()} submitBehavior="submit" />
        )} />
        <Controller control={control} name="email" render={({ field }) => (
          <Input ref={emailRef} label="Email" placeholder="you@example.com" keyboardType="email-address" autoCapitalize="none"
            autoComplete="email" textContentType="username" returnKeyType="next" value={field.value}
            onChangeText={field.onChange} onBlur={field.onBlur} error={errors.email?.message}
            onSubmitEditing={() => passwordRef.current?.focus()} submitBehavior="submit" />
        )} />
        <Controller control={control} name="password" render={({ field }) => (
          <Input ref={passwordRef} label="Пароль" placeholder="Мінімум 8 символів" secureTextEntry revealable autoComplete="new-password"
            textContentType="newPassword" returnKeyType="go" value={field.value} onChangeText={field.onChange}
            onBlur={field.onBlur} error={errors.password?.message} hint="Уникайте простих і поширених паролів."
            onSubmitEditing={() => void onSubmit()} />
        )} />
        {serverError ? (
          <Notice tone={serverError.network ? 'neutral' : 'danger'} text={serverError.text}
            icon={serverError.network ? { ios: 'wifi.slash', android: 'wifi_off' } : undefined} />
        ) : null}
        <Button title="Створити акаунт" size="lg" onPress={() => void onSubmit()} loading={isSubmitting} style={{ marginTop: spacing.xs }} />
      </View>
    </Screen>
  );
}
