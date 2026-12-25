import { FlatList } from 'react-native';

import { walletApi } from '../../api/endpoints';
import type { LedgerEntry } from '../../api/types';
import { Button, Empty, ErrorBanner, ListItem, Loading, Screen, Txt } from '../../components/ui';
import { usePaged } from '../../hooks/usePaged';
import { codeLabel, formatDateTime } from '../../utils/format';

export default function Ledger() {
  const list = usePaged<LedgerEntry>((page) => walletApi.ledger(page));
  return (
    <Screen scroll={false}>
      <ErrorBanner error={list.error} onRetry={list.refresh} />
      {list.loading ? <Loading /> : undefined}
      <FlatList
        data={list.items}
        keyExtractor={(item) => String(item.id)}
        refreshing={list.refreshing}
        onRefresh={list.refresh}
        onEndReached={list.loadMore}
        ListEmptyComponent={list.loading ? undefined : <Empty title="No ledger entries yet" />}
        ListFooterComponent={list.hasNext ? <Button variant="secondary" label="Load more" onPress={list.loadMore} loading={list.loadingMore} /> : undefined}
        renderItem={({ item }) => (
          <ListItem
            title={codeLabel(item.transaction_type)}
            subtitle={`${formatDateTime(item.created_at)} · ${codeLabel(item.status)}`}
            trailing={
              <Txt tone={item.direction === 'CREDIT' ? 'accent' : 'default'} style={{ fontWeight: '700' }}>
                {item.direction === 'CREDIT' ? '+' : '-'}
                {item.amount.display} {item.amount.currency}
              </Txt>
            }
          />
        )}
      />
    </Screen>
  );
}
