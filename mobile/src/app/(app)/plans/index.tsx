import { router } from 'expo-router';
import { FlatList } from 'react-native';

import { budgetsApi } from '../../../api/endpoints';
import type { ProjectPlan } from '../../../api/types';
import { Button, Empty, ErrorBanner, ListItem, Loading, Screen, Txt } from '../../../components/ui';
import { usePaged } from '../../../hooks/usePaged';
import { formatDateTime } from '../../../utils/format';

export default function Plans() {
  const list = usePaged<ProjectPlan>((page) => budgetsApi.plans(page));
  return (
    <Screen scroll={false}>
      <Txt tone="muted">Project plans you saved from assistant chats.</Txt>
      <ErrorBanner error={list.error} onRetry={list.refresh} />
      {list.loading ? <Loading /> : null}
      <FlatList
        data={list.items}
        keyExtractor={(item) => item.id}
        refreshing={list.refreshing}
        onRefresh={list.refresh}
        onEndReached={list.loadMore}
        ListEmptyComponent={list.loading ? undefined : <Empty title="No plans yet" message='Open a chat and choose "Save plan".' />}
        ListFooterComponent={list.hasNext ? <Button variant="secondary" label="Load more" onPress={list.loadMore} loading={list.loadingMore} /> : undefined}
        renderItem={({ item }) => (
          <ListItem title={item.title} subtitle={formatDateTime(item.created_at)} onPress={() => router.push({ pathname: '/plans/[id]', params: { id: item.id } })} />
        )}
      />
    </Screen>
  );
}
