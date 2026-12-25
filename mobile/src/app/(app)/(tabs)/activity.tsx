import { FlatList } from 'react-native';

import { accountApi } from '../../../api/endpoints';
import type { ActivityEvent } from '../../../api/types';
import { Button, Empty, ErrorBanner, ListItem, Loading, Pill, Screen, Txt, statusTone } from '../../../components/ui';
import { usePaged } from '../../../hooks/usePaged';
import { codeLabel, formatDateTime } from '../../../utils/format';

export default function Activity() {
  const list = usePaged<ActivityEvent>((page) => accountApi.activity(page));
  return (
    <Screen scroll={false}>
      <Txt tone="muted">Sensitive decisions and outcomes for actions you started.</Txt>
      <ErrorBanner error={list.error} onRetry={list.refresh} />
      {list.loading ? <Loading /> : undefined}
      <FlatList
        data={list.items}
        keyExtractor={(item) => item.id}
        refreshing={list.refreshing}
        onRefresh={list.refresh}
        onEndReached={list.loadMore}
        ListEmptyComponent={list.loading ? undefined : <Empty title="No activity yet" />}
        ListFooterComponent={list.hasNext ? <Button variant="secondary" label="Load more" onPress={list.loadMore} loading={list.loadingMore} /> : undefined}
        renderItem={({ item }) => (
          <ListItem
            title={codeLabel(item.action)}
            subtitle={[formatDateTime(item.created_at), item.reason_code ? codeLabel(item.reason_code) : ''].filter(Boolean).join(' · ')}
            trailing={<Pill label={codeLabel(item.outcome)} tone={statusTone(item.outcome)} />}
          />
        )}
      />
    </Screen>
  );
}
