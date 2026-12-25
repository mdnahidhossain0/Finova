import { router } from 'expo-router';

import { assistantApi } from '../../../api/endpoints';
import { Empty, ErrorBanner, ListItem, Loading, Screen, Txt } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';

export default function PartnerApps() {
  const { data, error, loading, refresh, refreshing } = useResource(() => assistantApi.apps());
  return (
    <Screen onRefresh={refresh} refreshing={refreshing}>
      <Txt tone="muted">Partner apps the assistant can browse for products.</Txt>
      <ErrorBanner error={error} onRetry={refresh} />
      {loading ? <Loading /> : null}
      {data && data.results.length === 0 ? <Empty title="No connected apps yet" /> : null}
      {data?.results.map((app) => (
        <ListItem
          key={app.slug}
          title={app.name}
          subtitle={[app.category, app.description].filter(Boolean).join(' · ')}
          onPress={() => router.push({ pathname: '/apps/[slug]', params: { slug: app.slug } })}
        />
      ))}
    </Screen>
  );
}
