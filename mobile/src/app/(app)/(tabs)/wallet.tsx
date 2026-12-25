import { router } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { walletApi } from '../../../api/endpoints';
import { useAuth } from '../../../auth/AuthProvider';
import { AccountNotices } from '../../../components/AccountNotices';
import { LocalEstimate, RatesAttribution } from '../../../components/LocalEstimate';
import { Button, Card, Empty, ErrorBanner, Eyebrow, ListItem, Loading, Pill, Screen, Section, Txt, statusTone } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';
import { formatDateTime } from '../../../utils/format';

export default function WalletHome() {
  const { user, refreshUser } = useAuth();
  const overview = useResource(() => walletApi.overview());
  const recent = useResource(() => walletApi.transfers(1));
  const canMove = user?.can_move_money ?? false;

  const refresh = () => {
    overview.refresh();
    recent.refresh();
    refreshUser().catch(() => undefined);
  };

  const data = overview.data;
  return (
    <Screen refreshing={overview.refreshing} onRefresh={refresh}>
      <AccountNotices user={user} />
      <ErrorBanner error={overview.error} onRetry={overview.refresh} />
      {overview.loading ? (
        <Loading label="Loading wallet" />
      ) : data ? (
        <Card>
          <Eyebrow>USDT wallet</Eyebrow>
          <Txt
            style={styles.balance}
            accessibilityLabel={`Available balance ${data.wallet.available.display} USDT`}
          >
            {data.wallet.available.display} <Txt tone="muted" style={styles.currency}>USDT</Txt>
          </Txt>
          <LocalEstimate amount={data.wallet.available} />
          <Txt tone="muted">
            Balance {data.wallet.balance.display} · Reserved {data.wallet.reserved.display}
          </Txt>
          <Txt tone="muted">
            Daily limit left: {data.transfer_limit.remaining ? `${data.transfer_limit.remaining.display} USDT` : 'Unlimited'}
          </Txt>
          {data.legacy_wallets.length > 0 ? (
            <Txt tone="muted">
              Older balances (read-only):{' '}
              {data.legacy_wallets
                .map((item) => `${item.balance.display} ${item.currency}${item.usd_equivalent ? ` (about ${item.usd_equivalent.display} USD)` : ''}`)
                .join(', ')}
            </Txt>
          ) : null}
        </Card>
      ) : null}
      <View style={styles.actions}>
        <View style={styles.action}>
          <Button label="Send" onPress={() => router.push('/transfer/new')} disabled={!canMove} accessibilityHint="Send USDT to another Finova user" />
        </View>
        <View style={styles.action}>
          <Button label="Request" variant="secondary" onPress={() => router.push('/request/new')} disabled={!canMove} />
        </View>
      </View>
      <View style={styles.actions}>
        <View style={styles.action}>
          <Button label="Receive USDT" variant="secondary" onPress={() => router.push('/receive')} />
        </View>
        <View style={styles.action}>
          <Button label="Send on-chain" variant="secondary" onPress={() => router.push('/send-usdt')} />
        </View>
      </View>
      <Section
        title="Recent transfers"
        action={<Button variant="secondary" label="Ledger" onPress={() => router.push('/ledger')} />}
      >
        <ErrorBanner error={recent.error} />
        {recent.loading ? <Loading /> : null}
        {recent.data && recent.data.results.length === 0 ? <Empty title="No transfers yet" message="Transfers you send or receive appear here." /> : null}
        {recent.data?.results.slice(0, 5).map((item) => (
          <ListItem
            key={item.id}
            title={`${item.direction === 'OUT' ? 'To' : 'From'} ${item.counterparty.name}`}
            subtitle={formatDateTime(item.created_at)}
            onPress={() => router.push({ pathname: '/transfer/[id]', params: { id: item.id } })}
            trailing={
              <View style={styles.trailing}>
                <Txt tone={item.direction === 'OUT' ? 'default' : 'accent'} style={styles.amount}>
                  {item.direction === 'OUT' ? '-' : '+'}
                  {item.amount.display}
                </Txt>
                <Pill label={item.status} tone={statusTone(item.status)} />
              </View>
            }
          />
        ))}
        {recent.data && recent.data.total > 5 ? (
          <Button variant="secondary" label="All transfers" onPress={() => router.push('/transfers')} />
        ) : null}
      </Section>
      <RatesAttribution />
    </Screen>
  );
}

const styles = StyleSheet.create({
  balance: { fontSize: 34, lineHeight: 42, fontWeight: '700' },
  currency: { fontSize: 18 },
  actions: { flexDirection: 'row', gap: 12 },
  action: { flex: 1 },
  trailing: { alignItems: 'flex-end', gap: 4 },
  amount: { fontWeight: '700' },
});
