import { router } from 'expo-router';
import { FlatList } from 'react-native';

import { budgetsApi } from '../../../api/endpoints';
import type { BudgetEstimate } from '../../../api/types';
import { Button, Empty, ErrorBanner, ListItem, Loading, Pill, Screen, Txt } from '../../../components/ui';
import { usePaged } from '../../../hooks/usePaged';
import { codeLabel, formatDateTime } from '../../../utils/format';

export default function Budgets() {
  const list = usePaged<BudgetEstimate>((page) => budgetsApi.budgets(page));
  return (
    <Screen scroll={false}>
      <Txt tone="muted">Budget drafts you saved from assistant chats.</Txt>
      <ErrorBanner error={list.error} onRetry={list.refresh} />
      {list.loading ? <Loading /> : null}
      <FlatList
        data={list.items}
        keyExtractor={(item) => item.id}
        refreshing={list.refreshing}
        onRefresh={list.refresh}
        onEndReached={list.loadMore}
        ListEmptyComponent={list.loading ? undefined : <Empty title="No budgets yet" message='Open a chat and choose "Save budget".' />}
        ListFooterComponent={list.hasNext ? <Button variant="secondary" label="Load more" onPress={list.loadMore} loading={list.loadingMore} /> : undefined}
        renderItem={({ item }) => (
          <ListItem
            title={item.title}
            subtitle={`Version ${item.version} · ${formatDateTime(item.created_at)}`}
            onPress={() => router.push({ pathname: '/budgets/[id]', params: { id: item.id } })}
            trailing={<Pill label={codeLabel(item.confidence)} tone={item.confidence === 'INSUFFICIENT' ? 'warning' : 'accent'} />}
          />
        )}
      />
    </Screen>
  );
}
