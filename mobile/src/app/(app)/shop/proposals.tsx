import { router } from 'expo-router';
import { FlatList } from 'react-native';

import { shoppingApi } from '../../../api/endpoints';
import type { Proposal } from '../../../api/types';
import { Button, Empty, ErrorBanner, ListItem, Loading, Pill, Screen, statusTone } from '../../../components/ui';
import { usePaged } from '../../../hooks/usePaged';
import { formatDateTime } from '../../../utils/format';

export default function Proposals() {
  const list = usePaged<Proposal>((page) => shoppingApi.proposals(page));
  return (
    <Screen scroll={false}>
      <ErrorBanner error={list.error} onRetry={list.refresh} />
      {list.loading ? <Loading /> : null}
      <FlatList
        data={list.items}
        keyExtractor={(item) => item.id}
        refreshing={list.refreshing}
        onRefresh={list.refresh}
        onEndReached={list.loadMore}
        ListEmptyComponent={list.loading ? undefined : <Empty title="No proposals yet" />}
        ListFooterComponent={list.hasNext ? <Button variant="secondary" label="Load more" onPress={list.loadMore} loading={list.loadingMore} /> : undefined}
        renderItem={({ item }) => (
          <ListItem
            title={item.title}
            subtitle={`${item.quantity} x ${item.unit_price.display} ${item.unit_price.currency} · ${formatDateTime(item.expires_at)}`}
            onPress={() => router.push({ pathname: '/shop/proposal/[id]', params: { id: item.id } })}
            trailing={<Pill label={item.status} tone={statusTone(item.status === 'APPROVED' ? 'APPROVED' : item.status)} />}
          />
        )}
      />
    </Screen>
  );
}
