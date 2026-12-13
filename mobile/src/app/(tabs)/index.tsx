import { router } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';

import { errorMessage } from '@/api/client';
import { useCategories, useFeatured, usePantryStats } from '@/api/hooks';
import { useAuth } from '@/auth/AuthContext';
import { Icon } from '@/components/Icon';
import { SearchField } from '@/components/Input';
import { ListGroup, ListRow, SectionHeader } from '@/components/List';
import { Pill, PillRow } from '@/components/Pill';
import { RecipeTile } from '@/components/RecipeCards';
import { Screen } from '@/components/Screen';
import { ErrorState, LoadingState } from '@/components/States';
import { Text } from '@/components/Text';
import { Touchable } from '@/components/Touchable';
import { putGenerated } from '@/store/generatedRecipes';
import { colors, radii, spacing } from '@/theme';
import { greeting, plural } from '@/utils/format';

export default function Home() {
  const { user } = useAuth();
  const [search, setSearch] = useState('');
  const featured = useFeatured();
  const stats = usePantryStats();
  const categories = useCategories();
  const firstName = user?.name?.split(' ')[0];

  return (
    <Screen tabRoot gap={spacing.xxxl} refreshing={featured.isRefetching || stats.isRefetching}
      onRefresh={() => { void featured.refetch(); void stats.refetch(); void categories.refetch(); }}>
      <View style={{ gap: spacing.lg }}>
        <View style={styles.topRow}>
          <Text variant="subhead" tone="secondary" style={{ flex: 1 }} numberOfLines={1}>
            {greeting()}{firstName ? `, ${firstName}` : ''}
          </Text>
          <Touchable onPress={() => router.push('/profile')} accessibilityLabel="Профіль" hitSlop={6} style={styles.avatar}>
            <Text variant="subhead" weight="600" tone="accent">{(firstName ?? '·')[0]?.toUpperCase()}</Text>
          </Touchable>
        </View>
        <Text variant="largeTitle" accessibilityRole="header">Що приготуємо{'\n'}сьогодні?</Text>
        <SearchField value={search} onChangeText={setSearch} placeholder="Страва або інгредієнт"
          onSubmitEditing={() => search.trim() && router.push({ pathname: '/recipes', params: { search: search.trim() } })} />
      </View>

      <Touchable feedback="scale" onPress={() => router.push('/recommend')} accessibilityLabel="Підібрати страву за описом"
        style={styles.smart}>
        <View style={styles.smartIcon}><Icon ios="sparkles" android="auto_awesome" size={17} color={colors.accent} /></View>
        <View style={{ flex: 1, gap: 2 }}>
          <Text variant="headline">Підібрати страву</Text>
          <Text variant="footnote">Опишіть, чого хочеться, — врахуємо продукти, час і обмеження</Text>
        </View>
        <Icon ios="chevron.right" android="chevron_right" size={13} color={colors.textTertiary} />
      </Touchable>

      <View>
        <SectionHeader title="Для вас" action="Усі рецепти" onAction={() => router.push('/recipes')} />
        {featured.isLoading ? (
          <LoadingState />
        ) : featured.isError ? (
          <ErrorState message={errorMessage(featured.error)} onRetry={() => featured.refetch()} />
        ) : featured.data?.results.length ? (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.bleed} contentContainerStyle={styles.carousel}
            decelerationRate="fast" snapToInterval={220 + spacing.lg} snapToAlignment="start">
            {featured.data.results.map((item) => (
              <RecipeTile key={item.key} item={item} onPress={() =>
                item.recipe_id ? router.push(`/recipe/${item.recipe_id}`) : router.push(`/generated/${putGenerated(item, null)}`)} />
            ))}
          </ScrollView>
        ) : (
          <Text variant="subhead" tone="secondary">Немає рецептів, що відповідають вашим обмеженням.</Text>
        )}
      </View>

      {categories.data?.some((c) => c.count > 0) ? (
        <View>
          <SectionHeader title="Категорії" />
          <PillRow>
            {categories.data.filter((c) => c.count > 0).map((c) => (
              <Pill key={c.code} label={c.label} count={c.count}
                onPress={() => router.push({ pathname: '/recipes', params: { category: c.code, title: c.label } })} />
            ))}
          </PillRow>
        </View>
      ) : null}

      <View>
        <SectionHeader title="Моя кухня" action="Відкрити" onAction={() => router.push('/kitchen')} />
        <ListGroup>
          {stats.data && stats.data.total > 0 ? (
            <ListRow key="total" icon={{ ios: 'refrigerator', android: 'kitchen' }} title="Продукти вдома"
              value={`${stats.data.total}`} accessory="chevron" onPress={() => router.push('/kitchen')} />
          ) : (
            <ListRow key="empty" icon={{ ios: 'plus.circle', android: 'add_circle_outline' }} title="Додайте продукти"
              subtitle="Тоді рекомендації враховуватимуть те, що у вас уже є" accessory="chevron" onPress={() => router.push('/pantry-item')} />
          )}
          {stats.data?.expiring_soon.length ? (
            <ListRow key="exp" icon={{ ios: 'clock', android: 'schedule' }} title="Скоро зіпсуються"
              subtitle={stats.data.expiring_soon.map((i) => i.ingredient.name.toLowerCase()).join(', ')}
              value={`${stats.data.expiring_soon.length} ${plural(stats.data.expiring_soon.length, ['продукт', 'продукти', 'продуктів'])}`}
              accessory="chevron" onPress={() => router.push('/kitchen')} />
          ) : null}
          {stats.data?.expired_count ? (
            <ListRow key="expired" icon={{ ios: 'exclamationmark.circle', android: 'error_outline' }} title="Термін минув"
              value={`${stats.data.expired_count}`} accessory="chevron" onPress={() => router.push('/kitchen')} />
          ) : null}
        </ListGroup>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  topRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  avatar: { width: 34, height: 34, borderRadius: 17, backgroundColor: colors.sageSurface, alignItems: 'center', justifyContent: 'center' },
  smart: { flexDirection: 'row', alignItems: 'center', gap: spacing.md + 2, padding: spacing.lg, borderRadius: radii.lg, backgroundColor: colors.sageSurface },
  smartIcon: { width: 36, height: 36, borderRadius: 18, backgroundColor: colors.background, alignItems: 'center', justifyContent: 'center' },
  bleed: { marginHorizontal: -spacing.gutter },
  carousel: { paddingHorizontal: spacing.gutter, gap: spacing.lg },
});
