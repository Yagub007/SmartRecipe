import { StyleSheet, View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useMLMetrics } from '@/api/hooks';
import type { RankingMetrics } from '@/api/types';
import { ListGroup, ListRow } from '@/components/List';
import { Screen } from '@/components/Screen';
import { EmptyState, ErrorState, LoadingState } from '@/components/States';
import { Text } from '@/components/Text';
import { colors, radii, spacing } from '@/theme';

const GROUP_LABELS: Record<string, string> = { categories: 'Тип страви', diets: 'Дієтичні наміри', prefs: 'Побажання' };
const SUBSET_LABELS: Record<string, string> = {
  all: 'Усі тестові користувачі',
  with_history: 'З історією взаємодій',
  cold_start: 'Без історії (холодний старт)',
  production_top8: 'Як у застосунку: топ-8 + змішування',
};
const MODEL_LABELS: Record<string, string> = {
  baseline: 'Базовий алгоритм', gbrt: 'Градієнтний бустинг', ridge: 'Лінійна модель', blend: 'ML + базова оцінка',
  gbrt_sim_only: 'Бустинг без реальних даних', random: 'Випадковий порядок', popularity: 'Популярність',
};
const pct = (v: number) => `${Math.round(v * 1000) / 10}`.replace('.', ',');

function Cell({ children, strong, flex = 1 }: { children: React.ReactNode; strong?: boolean; flex?: number }) {
  return (
    <Text variant="footnote" weight={strong ? '600' : '400'} tone={strong ? 'primary' : 'secondary'}
      style={{ flex, textAlign: flex === 1 ? 'right' : 'left', fontVariant: ['tabular-nums'] }}>{children}</Text>
  );
}

function Table({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <View style={styles.table}>
      <View style={styles.tr}>{head.map((h, i) => <Cell key={h} strong flex={i === 0 ? 2.2 : 1}>{h}</Cell>)}</View>
      {rows.map((r) => (
        <View key={String(r[0])} style={[styles.tr, styles.trSep]}>
          {r.map((c, i) => <Cell key={i} flex={i === 0 ? 2.2 : 1}>{c}</Cell>)}
        </View>
      ))}
    </View>
  );
}

/** «Аналітика ML»: how the own models were trained and how they compare with the baselines. */
export default function MLAnalytics() {
  const m = useMLMetrics();
  if (m.isLoading) return <Screen><LoadingState /></Screen>;
  if (m.isError || !m.data) return <Screen><ErrorState message={errorMessage(m.error)} onRetry={() => m.refetch()} /></Screen>;
  const d = m.data;
  if (!d.available || !d.intent || !d.ranker) {
    return (
      <Screen>
        <EmptyState icon={{ ios: 'cpu', android: 'memory' }} title="Моделі ще не натреновано"
          message={d.message ?? 'Працює базовий алгоритм SmartRecipe.'} />
      </Screen>
    );
  }
  const maxImp = Math.max(...d.ranker.feature_importances.map((f) => f.importance), 0.0001);
  const rankRow = (name: string, r: RankingMetrics) => [MODEL_LABELS[name] ?? name, pct(r['ndcg@3']), pct(r['ndcg@5']), pct(r['precision@3']), pct(r.mrr)];

  return (
    <Screen refreshing={m.isRefetching} onRefresh={() => m.refetch()} gap={spacing.xxl}>
      <ListGroup header="Модель" footer="Усі моделі працюють на сервері офлайн, без зовнішніх API. Безпеку щодо алергенів перевіряє окремий детермінований фільтр, а не ML.">
        <ListRow key="id" title="Версія" value={d.model_id} />
        <ListRow key="date" title="Натреновано" value={d.created_at?.slice(0, 10)} />
        <ListRow key="sec" title="Час навчання" value={`${String(d.training_seconds).replace('.', ',')} с${d.mode === 'quick' ? ' (швидкий режим)' : ''}`} />
      </ListGroup>

      <View style={{ gap: spacing.md }}>
        <Text variant="title3" accessibilityRole="header">Розуміння запитів</Text>
        <Text variant="footnote" tone="secondary">
          TF-IDF (символьні та словесні n-грами) + логістична регресія. Навчання: {d.intent.dataset.train} запитів; тест на {d.intent.dataset.test_handwritten} запитах, написаних вручну. Мікро-F1, %.
        </Text>
        <Table head={['Група', 'Правила', 'ML', 'Разом']}
          rows={d.intent.handwritten.map((r) => [GROUP_LABELS[r.group] ?? r.group, pct(r.rules_f1), pct(r.ml_f1), pct(r.union_f1)])} />
        <Text variant="footnote" tone="secondary">
          Час: {pct(d.intent.time_accuracy.ml)}% (правила {pct(d.intent.time_accuracy.rules)}%). Порції: {pct(d.intent.servings_accuracy.ml)}% (правила {pct(d.intent.servings_accuracy.rules)}%).
          «Разом» — об’єднання правил і ML, як у застосунку: жоден парсер не може прибрати обмеження, знайдене іншим.
        </Text>
      </View>

      <View style={{ gap: spacing.md }}>
        <Text variant="title3" accessibilityRole="header">Ранжування рецептів</Text>
        <Text variant="footnote" tone="secondary">
          Learning-to-rank на синтетичних взаємодіях: {d.ranker.dataset.sessions} сесій, {d.ranker.dataset.rows} пар «користувач–рецепт»; тест на {d.ranker.dataset.test_users} нових користувачах. Метрики, %.
        </Text>
        {Object.entries(d.ranker.subsets).map(([name, models]) => (
          <View key={name} style={{ gap: spacing.xs }}>
            <Text variant="subhead" weight="600">{SUBSET_LABELS[name] ?? name}</Text>
            <Table head={['Модель', 'NDCG@3', 'NDCG@5', 'P@3', 'MRR']} rows={Object.entries(models).map(([k, r]) => rankRow(k, r))} />
          </View>
        ))}
      </View>

      {d.ranker.real ? (
        <View style={{ gap: spacing.md }}>
          <Text variant="title3" accessibilityRole="header">Реальні користувачі Food.com</Text>
          <Text variant="footnote" tone="secondary">
            {d.ranker.real.source.ratings.toLocaleString('uk-UA')} справжніх оцінок, {d.ranker.real.source.recipes.toLocaleString('uk-UA')} рецептів.
            Тест: {d.ranker.real.test_users} нових користувачів — чи поставить модель рецепт, який людина оцінила наступним, вище за 19 популярних альтернатив.
          </Text>
          <Table head={['Модель', 'NDCG@3', 'NDCG@5', 'P@3', 'MRR']} rows={Object.entries(d.ranker.real.results).map(([k, r]) => rankRow(k, r))} />
          <Text variant="caption" tone="tertiary">{d.ranker.real.source.citation}</Text>
        </View>
      ) : null}

      {d.ranker.tuning ? (
        <ListGroup header="Підбір гіперпараметрів" footer="Перехресна перевірка з групуванням за користувачами: жоден користувач не потрапляє одночасно в навчання і перевірку.">
          <ListRow key="cfg" title="Конфігурацій × блоків" value={`${d.ranker.tuning.configs} × ${d.ranker.tuning.folds}`} />
          <ListRow key="best" title="Найкраща NDCG@5 (CV)" value={pct(d.ranker.tuning['best_cv_ndcg@5'])} />
          <ListRow key="par" title="Параметри" subtitle={Object.entries(d.ranker.tuning.best_params).map(([k, v]) => `${k}=${v}`).join(', ')} />
          {Object.entries(d.intent_tuning ?? {}).map(([g, t]) => (
            <ListRow key={g} title={`Класифікатор: ${GROUP_LABELS[g] ?? g}`} value={`F1 ${pct(t.best_cv_f1)}`}
              subtitle={Object.entries(t.best_params).map(([k, v]) => `${k}=${Array.isArray(v) ? v.join('–') : v}`).join(', ')} />
          ))}
        </ListGroup>
      ) : null}

      <View style={{ gap: spacing.md }}>
        <Text variant="title3" accessibilityRole="header">Найважливіші ознаки</Text>
        {d.ranker.feature_importances.map((f) => (
          <View key={f.feature} style={{ gap: 4 }}>
            <View style={styles.tr}>
              <Text variant="footnote" style={{ flex: 1 }}>{f.label}</Text>
              <Text variant="caption" tone="tertiary">{pct(f.importance)}%</Text>
            </View>
            <View style={styles.barTrack}><View style={[styles.bar, { width: `${(f.importance / maxImp) * 100}%` }]} /></View>
          </View>
        ))}
        <Text variant="caption" tone="tertiary">Пояснення до кожної рекомендації будуються з точного внеску ознак у прогноз моделі.</Text>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  table: { backgroundColor: colors.surface, borderRadius: radii.md, paddingHorizontal: spacing.md, paddingVertical: spacing.xs },
  tr: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingVertical: spacing.xs + 2 },
  trSep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.separator },
  barTrack: { height: 6, borderRadius: 3, backgroundColor: colors.fill, overflow: 'hidden' },
  bar: { height: 6, borderRadius: 3, backgroundColor: colors.sage },
});
