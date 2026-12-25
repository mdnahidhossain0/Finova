import { Stack, useLocalSearchParams } from 'expo-router';

import { assistantApi } from '../../../api/endpoints';
import { useAuth } from '../../../auth/AuthProvider';
import { ProductRow } from '../../../components/ProductRow';
import { Empty, ErrorBanner, Loading, Screen, Section, Txt } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';

export default function PartnerAppDetail() {
  const { slug } = useLocalSearchParams<{ slug: string }>();
  const { user } = useAuth();
  const { data, error, loading, refresh, refreshing } = useResource(() => assistantApi.app(String(slug)), [slug]);
  return (
    <Screen onRefresh={refresh} refreshing={refreshing}>
      <Stack.Screen options={{ title: data?.app.name ?? 'App' }} />
      <ErrorBanner error={error} onRetry={refresh} />
      {loading ? <Loading /> : null}
      {data ? (
        <>
          <Txt tone="muted">{data.app.description}</Txt>
          <Section title="Products">
            {data.products.length === 0 ? <Empty title="No products in stock" /> : null}
            {data.products.map((item) => <ProductRow key={item.id} item={item} disabled={!user?.can_move_money} />)}
          </Section>
        </>
      ) : null}
    </Screen>
  );
}
