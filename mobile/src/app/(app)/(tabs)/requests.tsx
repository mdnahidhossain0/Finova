import { router } from 'expo-router';
import { useState } from 'react';
import { FlatList, StyleSheet, View } from 'react-native';

import { requestsApi } from '../../../api/endpoints';
import type { MoneyRequest } from '../../../api/types';
import { useAuth } from '../../../auth/AuthProvider';
import { Button, Empty, ErrorBanner, ListItem, Loading, Pill, Screen, Txt, statusTone } from '../../../components/ui';
import { usePaged } from '../../../hooks/usePaged';
import { useAppTheme } from '../../../theme/ThemeProvider';
import { formatDateTime } from '../../../utils/format';

type Role = 'incoming' | 'outgoing';

export default function Requests() {
  const { user } = useAuth();
  const { colors } = useAppTheme();
  const [role, setRole] = useState<Role>('incoming');
  const list = usePaged<MoneyRequest>((page) => requestsApi.list(role, page), role);

  return (
    <Screen scroll={false}>
      <View style={styles.segment} accessibilityRole="tablist">
        {(['incoming', 'outgoing'] as const).map((value) => (
          <View key={value} style={styles.segmentItem}>
            <Button
              label={value === 'incoming' ? 'To pay' : 'Sent by me'}
              variant={role === value ? 'primary' : 'secondary'}
              onPress={() => setRole(value)}
              accessibilityHint={`Show ${value} money requests`}
            />
          </View>
        ))}
      </View>
      <Button label="New request" variant="secondary" onPress={() => router.push('/request/new')} disabled={!user?.can_move_money} />
      <ErrorBanner error={list.error} onRetry={list.refresh} />
      {list.loading ? <Loading /> : undefined}
      <FlatList
        data={list.items}
        keyExtractor={(item) => item.id}
        refreshing={list.refreshing}
        onRefresh={list.refresh}
        onEndReached={list.loadMore}
        ListEmptyComponent={list.loading ? undefined : <Empty title="No money requests" message={role === 'incoming' ? 'Requests people send you appear here.' : 'Requests you send appear here.'} />}
        ListFooterComponent={list.hasNext ? <Button variant="secondary" label="Load more" onPress={list.loadMore} loading={list.loadingMore} /> : undefined}
        renderItem={({ item }) => (
          <ListItem
            title={role === 'incoming' ? `From ${item.requester.name}` : `To ${item.payer.name}`}
            subtitle={[item.note, formatDateTime(item.created_at)].filter(Boolean).join(' · ')}
            onPress={() => router.push({ pathname: '/request/[id]', params: { id: item.id } })}
            trailing={
              <View style={styles.trailing}>
                <Txt style={[styles.amount, { color: colors.text }]}>{item.amount.display}</Txt>
                <Pill label={item.status} tone={statusTone(item.status)} />
              </View>
            }
          />
        )}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  segment: { flexDirection: 'row', gap: 8 },
  segmentItem: { flex: 1 },
  trailing: { alignItems: 'flex-end', gap: 4 },
  amount: { fontWeight: '700' },
});
