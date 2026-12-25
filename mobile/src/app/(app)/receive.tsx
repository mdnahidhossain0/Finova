import * as Clipboard from 'expo-clipboard';
import { useState } from 'react';

import { ApiError } from '../../api/client';
import { custodyApi } from '../../api/endpoints';
import { useAuth } from '../../auth/AuthProvider';
import { Banner, Button, Card, Empty, ErrorBanner, Eyebrow, ListItem, Loading, Pill, Row, Screen, Section, Txt, statusTone } from '../../components/ui';
import { useResource } from '../../hooks/useResource';
import { formatDateTime } from '../../utils/format';

export default function Receive() {
  const { user } = useAuth();
  const overview = useResource(() => custodyApi.overview());
  const deposits = useResource(() => custodyApi.deposits(1));
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

  const createAddress = async (network: string) => {
    setBusy(network);
    setError(null);
    try {
      await custodyApi.depositAddress(network);
      overview.refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'The deposit address could not be created.');
    } finally {
      setBusy(null);
    }
  };

  const copy = async (value: string) => {
    await Clipboard.setStringAsync(value);
    setCopied(value);
  };

  const data = overview.data;
  return (
    <Screen onRefresh={() => { overview.refresh(); deposits.refresh(); }} refreshing={overview.refreshing}>
      <Card>
        <Eyebrow>From another Finova user</Eyebrow>
        <Txt>Share your transfer key. Internal transfers arrive instantly with no network fee.</Txt>
        <Row label="Your transfer key" value={user?.transfer_key ?? ''} mono />
        <Button variant="secondary" label={copied === user?.transfer_key ? 'Copied' : 'Copy transfer key'} onPress={() => user && copy(user.transfer_key)} />
      </Card>
      <ErrorBanner error={overview.error} onRetry={overview.refresh} />
      {error ? <Banner tone="danger" message={error} /> : null}
      {overview.loading ? <Loading /> : null}
      {data && !data.enabled ? (
        <Banner tone="info" title="On-chain deposits are not available yet" message="USDT deposits on TON and Polygon open once custody is set up. You can still receive from Finova users." />
      ) : null}
      {data?.networks.map((network) => (
        <Card key={network.code}>
          <Eyebrow>{`USDT on ${network.name}`}</Eyebrow>
          <Txt tone="warning">{network.warning}</Txt>
          <Row label="Token" value={network.token_standard} />
          <Row label="Typical network fee" value={network.fee_estimate} />
          <Row label="Minimum deposit" value={`${data.minimum_deposit.display} USDT`} />
          {network.deposit_address ? (
            <>
              <Row label="Your deposit address" value={network.deposit_address.address} mono />
              <Button variant="secondary" label={copied === network.deposit_address.address ? 'Copied' : 'Copy address'} onPress={() => copy(network.deposit_address!.address)} />
            </>
          ) : (
            <Button
              label={network.ready ? 'Create deposit address' : 'Not available yet'}
              onPress={() => createAddress(network.code)}
              disabled={!network.ready || !user?.can_move_money}
              loading={busy === network.code}
            />
          )}
        </Card>
      ))}
      <Section title="Recent deposits">
        <ErrorBanner error={deposits.error} />
        {deposits.data?.results.length === 0 ? <Empty title="No deposits yet" /> : null}
        {deposits.data?.results.map((item) => (
          <ListItem
            key={item.id}
            title={`${item.amount} USDT on ${item.network}`}
            subtitle={formatDateTime(item.created_at)}
            trailing={<Pill label={item.status_label} tone={statusTone(item.status)} />}
          />
        ))}
      </Section>
    </Screen>
  );
}
