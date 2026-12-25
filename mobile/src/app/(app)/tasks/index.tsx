import { router } from 'expo-router';
import { useState } from 'react';
import { FlatList, StyleSheet, View } from 'react-native';

import { tasksApi } from '../../../api/endpoints';
import type { TaskSummary } from '../../../api/types';
import { useAuth } from '../../../auth/AuthProvider';
import { Button, Empty, ErrorBanner, ListItem, Loading, Pill, Screen, Txt, statusTone } from '../../../components/ui';
import { usePaged } from '../../../hooks/usePaged';
import { codeLabel, formatDateTime } from '../../../utils/format';

type Role = 'all' | 'owner' | 'worker';
const ROLES: { value: Role; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'owner', label: 'I created' },
  { value: 'worker', label: 'Assigned to me' },
];

export default function Tasks() {
  const { user } = useAuth();
  const [role, setRole] = useState<Role>('all');
  const list = usePaged<TaskSummary>((page) => tasksApi.list(role, page), role);
  return (
    <Screen scroll={false}>
      <Txt tone="muted">Pay another Finova user for work. Funds are held, released only after you verify the result, and can be disputed.</Txt>
      <View style={styles.segment}>
        {ROLES.map((item) => (
          <View key={item.value} style={styles.flex}>
            <Button label={item.label} variant={role === item.value ? 'primary' : 'secondary'} onPress={() => setRole(item.value)} />
          </View>
        ))}
      </View>
      <Button variant="secondary" label="New task" onPress={() => router.push('/tasks/new')} disabled={!user?.can_move_money} />
      <ErrorBanner error={list.error} onRetry={list.refresh} />
      {list.loading ? <Loading /> : null}
      <FlatList
        data={list.items}
        keyExtractor={(item) => item.id}
        refreshing={list.refreshing}
        onRefresh={list.refresh}
        onEndReached={list.loadMore}
        ListEmptyComponent={list.loading ? undefined : <Empty title="No tasks yet" />}
        ListFooterComponent={list.hasNext ? <Button variant="secondary" label="Load more" onPress={list.loadMore} loading={list.loadingMore} /> : undefined}
        renderItem={({ item }) => (
          <ListItem
            title={item.title}
            subtitle={`${item.role === 'OWNER' ? `Worker: ${item.worker.name}` : `From: ${item.owner.name}`} · due ${formatDateTime(item.deadline)}`}
            onPress={() => router.push({ pathname: '/tasks/[id]', params: { id: item.id } })}
            trailing={<Pill label={codeLabel(item.status)} tone={statusTone(item.status)} />}
          />
        )}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  segment: { flexDirection: 'row', gap: 8 },
  flex: { flex: 1 },
});
