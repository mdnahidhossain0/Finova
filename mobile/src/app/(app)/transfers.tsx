import { router } from 'expo-router';
import { FlatList, View } from 'react-native';

import { walletApi } from '../../api/endpoints';
import type { Transfer } from '../../api/types';
import { Button, Empty, ErrorBanner, ListItem, Loading, Pill, Screen, Txt, statusTone } from '../../components/ui';
import { usePaged } from '../../hooks/usePaged';
import { formatDateTime } from '../../utils/format';

export default function Transfers() {
  const list = usePaged<Transfer>((page) => walletApi.transfers(page));
  return (
    <Screen scroll={false}>
      <ErrorBanner error={list.error} onRetry={list.refresh} />
      {list.loading ? <Loading /> : undefined}
      <FlatList
        data={list.items}
        keyExtractor={(item) => item.id}
        refreshing={list.refreshing}
        onRefresh={list.refresh}
        onEndReached={list.loadMore}
        ListEmptyComponent={list.loading ? undefined : <Empty title="No transfers yet" />}
        ListFooterComponent={list.hasNext ? <Button variant="secondary" label="Load more" onPress={list.loadMore} loading={list.loadingMore} /> : undefined}
        renderItem={({ item }) => (
          <ListItem
            title={`${item.direction === 'OUT' ? 'To' : 'From'} ${item.counterparty.name}`}
            subtitle={formatDateTime(item.created_at)}
            onPress={() => router.push({ pathname: '/transfer/[id]', params: { id: item.id } })}
            trailing={
              <View style={{ alignItems: 'flex-end', gap: 4 }}>
                <Txt style={{ fontWeight: '700' }}>{item.direction === 'OUT' ? '-' : '+'}{item.amount.display}</Txt>
                <Pill label={item.status} tone={statusTone(item.status)} />
              </View>
            }
          />
        )}
      />
    </Screen>
  );
}
