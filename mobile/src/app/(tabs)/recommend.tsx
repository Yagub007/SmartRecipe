import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Keyboard, StyleSheet, View } from 'react-native';
import Animated, { FadeIn } from 'react-native-reanimated';

import { errorMessage } from '@/api/client';
import { useExclusions, useLLMStatus, useMyRestrictions, useRecommend } from '@/api/hooks';
import type { RecommendationResponse } from '@/api/types';
import { Button, IconButton } from '@/components/Button';
import { Icon } from '@/components/Icon';
import { Input } from '@/components/Input';
import { ListGroup, ListRow } from '@/components/List';
import { Pill, PillRow, Segmented } from '@/components/Pill';
import { RecommendationResult } from '@/components/RecommendationResult';
import { Screen } from '@/components/Screen';
import { EmptyState, ErrorState, Notice } from '@/components/States';
import { Text } from '@/components/Text';
import { putGenerated } from '@/store/generatedRecipes';
import { colors, spacing } from '@/theme';
import { plural } from '@/utils/format';

const TIMES: { value: number | null; label: string }[] = [
  { value: null, label: 'Будь-який' }, { value: 15, label: '15 хв' }, { value: 30, label: '30 хв' }, { value: 45, label: '45 хв' }, { value: 60, label: '60 хв' },
];
const CATEGORIES = [
  { code: null, label: 'Будь-що' }, { code: 'breakfast', label: 'Сніданок' }, { code: 'main', label: 'Основна' },
  { code: 'soup', label: 'Суп' }, { code: 'salad', label: 'Салат' }, { code: 'snack', label: 'Закуска' }, { code: 'dessert', label: 'Десерт' },
] as const;
const EXAMPLES = ['Курка, макарони і сир — щось ситне', 'Легкий сніданок з яєць', 'Веганський суп до 30 хвилин'];
const LOADING_STEPS = ['Аналізуємо запит…', 'Шукаємо відповідні рецепти…', 'Перевіряємо обмеження…', 'Упорядковуємо результати…'];

export default function Recommend() {
  const [query, setQuery] = useState('');
  const [maxTime, setMaxTime] = useState<number | null>(null);
  const [category, setCategory] = useState<string | null>(null);
  const [aiWanted, setAiWanted] = useState(true);
  const [allowGeneration, setAllowGeneration] = useState(true);
  const [result, setResult] = useState<RecommendationResponse | null>(null);
  const [step, setStep] = useState(0);
  const restrictions = useMyRestrictions();
  const exclusions = useExclusions();
  const llm = useLLMStatus();
  const recommend = useRecommend();

  const llmAvailable = llm.data?.status === 'ready' || llm.data?.status === 'demo';
  const localML = llm.data?.provider === 'local';
  const aiOn = aiWanted && llmAvailable;

  useEffect(() => {
    if (!recommend.isPending) return;
    const t = setInterval(() => setStep((s) => Math.min(s + 1, LOADING_STEPS.length - 1)), 1600);
    return () => clearInterval(t);
  }, [recommend.isPending]);

  const submit = () => {
    Keyboard.dismiss();
    setStep(0);
    recommend.mutate(
      { query: query.trim(), max_time: maxTime, category, allow_generation: aiOn && allowGeneration && !localML, mode: aiOn ? 'auto' : 'deterministic' },
      { onSuccess: (data) => setResult(data) },
    );
  };

  const restrictionSummary = [
    ...(restrictions.data ?? []).map((r) => r.name),
    ...(exclusions.data ?? []).map((e) => `без: ${e.ingredient.name.toLowerCase()}`),
  ];
  const aiSubtitle = !llm.data
    ? 'Перевіряємо налаштування…'
    : llm.data.status === 'ready'
      ? localML
        ? 'Власна ML-модель розуміє запит, упорядковує й пояснює результати; безпеку перевіряє алгоритм'
        : 'Модель упорядковує й пояснює результати; безпеку перевіряє алгоритм'
      : llm.data.message;

  return (
    <Screen tabRoot title="Підбір" headerRight={
      <IconButton ios="clock.arrow.circlepath" android="history" label="Історія рекомендацій" onPress={() => router.push('/history')} />
    }>
      <View style={{ gap: spacing.md }}>
        <Input
          placeholder="Чого хочеться? Напр.: курка, макарони і сир — щось ситне до 30 хвилин"
          value={query}
          onChangeText={setQuery}
          multiline
          maxLength={500}
          style={{ minHeight: 88 }}
          accessibilityLabel="Ваш запит"
        />
        {!query ? (
          <PillRow>
            {EXAMPLES.map((e) => <Pill key={e} label={e} onPress={() => setQuery(e)} />)}
          </PillRow>
        ) : null}
      </View>

      <View style={{ gap: spacing.sm + 2 }}>
        <Text variant="overline">Час приготування</Text>
        <Segmented options={TIMES} value={maxTime} onChange={setMaxTime} label="Час приготування" />
      </View>

      <View style={{ gap: spacing.sm + 2 }}>
        <Text variant="overline">Тип страви</Text>
        <PillRow>
          {CATEGORIES.map((c) => <Pill key={String(c.code)} label={c.label} selected={category === c.code} onPress={() => setCategory(c.code)} />)}
        </PillRow>
      </View>

      <ListGroup>
        <ListRow key="diet" icon={{ ios: 'checkmark.shield', android: 'verified_user' }} title="Обмеження"
          subtitle={restrictionSummary.length ? restrictionSummary.join(' · ') : 'Не вказані — рецепти не перевіряються на алергени'}
          accessory="chevron" onPress={() => router.push('/profile')} />
        <ListRow key="ai" icon={{ ios: 'sparkles', android: 'auto_awesome' }} title={localML ? 'ML-ранжування' : 'Ранжування ШІ'} subtitle={aiSubtitle}
          switchValue={aiOn} onSwitch={setAiWanted} switchDisabled={!llmAvailable} />
        {aiOn && !localML ? (
          <ListRow key="gen" icon={{ ios: 'lightbulb', android: 'lightbulb' }} title="Нові ідеї від ШІ"
            subtitle="Позначаються окремо й перевіряються автоматично" switchValue={allowGeneration} onSwitch={setAllowGeneration} />
        ) : null}
      </ListGroup>

      <Button title="Підібрати рецепти" size="lg" loading={recommend.isPending} onPress={submit} />

      {recommend.isPending ? (
        <Animated.View entering={FadeIn} style={styles.loading} accessibilityLiveRegion="polite">
          <ActivityIndicator color={colors.textTertiary} />
          <Text variant="subhead" tone="secondary">{LOADING_STEPS[step]}</Text>
        </Animated.View>
      ) : recommend.isError ? (
        <ErrorState title="Не вдалося отримати рекомендації" message={errorMessage(recommend.error)} onRetry={submit} />
      ) : result ? (
        <Results result={result} />
      ) : null}
    </Screen>
  );
}

function Results({ result }: { result: RecommendationResponse }) {
  const n = result.results.length;
  const llmProblem = result.llm.status !== 'ok' && result.llm.status !== 'disabled' && result.llm.status !== 'demo';
  return (
    <Animated.View entering={FadeIn.duration(250)} style={{ gap: spacing.xxl }}>
      <View style={{ gap: spacing.sm }}>
        <Text variant="title2" accessibilityRole="header">
          {n ? `${n} ${plural(n, ['рецепт', 'рецепти', 'рецептів'])} для вас` : 'Нічого не знайдено'}
        </Text>
        <View style={styles.source}>
          <Icon ios={result.ranking.source === 'ml' ? 'cpu' : result.ranking.source === 'llm' ? 'sparkles' : 'list.number'}
            android={result.ranking.source === 'ml' ? 'memory' : result.ranking.source === 'llm' ? 'auto_awesome' : 'format_list_numbered'}
            size={13} color={colors.textSecondary} />
          <Text variant="footnote" style={{ flex: 1 }}>{result.ranking.label}{result.llm.cached ? ' (з кешу)' : ''}</Text>
        </View>
        {llmProblem && result.llm.message ? <Notice text={result.llm.message} /> : null}
        {result.pantry.message ? <Notice text={result.pantry.message} icon={{ ios: 'refrigerator', android: 'kitchen' }} /> : null}
        {result.relevance.no_direct_match ? (
          <Notice tone="warning" text="Жоден доступний рецепт не містить згаданих продуктів. Показано найближчі варіанти." />
        ) : null}
        {result.summary ? <Text variant="subhead" tone="secondary">{result.summary}</Text> : null}
      </View>

      {n === 0 ? (
        <EmptyState icon={{ ios: 'fork.knife', android: 'restaurant' }} title="Немає відповідних рецептів"
          message="Спробуйте збільшити час, змінити тип страви або послабити запит." />
      ) : (
        result.results.map((item, i) => (
          <RecommendationResult key={item.key} item={item} index={i} pantryKnown={!result.pantry.is_empty || result.pantry.declared_available.length > 0}
            onPress={() => item.recipe_id ? router.push(`/recipe/${item.recipe_id}`) : router.push(`/generated/${putGenerated(item, result.request_id ?? null)}`)} />
        ))
      )}

      {result.excluded.count > 0 ? (
        <View style={{ gap: 4 }}>
          <Text variant="footnote" weight="600" tone="secondary">
            Приховано {result.excluded.count} {plural(result.excluded.count, ['рецепт', 'рецепти', 'рецептів'])} через ваші обмеження
          </Text>
          {result.excluded.examples.slice(0, 3).map((e) => (
            <Text key={e.name} variant="footnote" tone="tertiary">{e.name}: {e.reason}</Text>
          ))}
        </View>
      ) : null}
      {result.warnings.filter((w) => !w.startsWith('Згенерований')).map((w) => (
        <Text key={w} variant="footnote" tone="warning">{w}</Text>
      ))}
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  loading: { alignItems: 'center', gap: spacing.sm, paddingVertical: spacing.xl },
  source: { flexDirection: 'row', alignItems: 'center', gap: 6 },
});
