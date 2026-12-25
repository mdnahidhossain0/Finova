import { useLocalSearchParams } from 'expo-router';

import { walletApi } from '../../../api/endpoints';
import { Card, ErrorBanner, Loading, Pill, Row, Screen, Title, statusTone } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';
import { formatDateTime } from '../../../utils/format';

export default function TransferDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data, error, loading, refresh, refreshing } = useResource(() => walletApi.transfer(String(id)), [id]);
  const transfer = data?.transfer;
  return (
    <Screen onRefresh={refresh} refreshing={refreshing}>
      <ErrorBanner error={error} onRetry={refresh} />
      {loading ? <Loading /> : null}
      {transfer ? (
        <>
          <Title>
            {transfer.direction === 'OUT' ? '-' : '+'}
            {transfer.amount.display} {transfer.amount.currency}
          </Title>
          <Pill label={transfer.status} tone={statusTone(transfer.status)} />
          <Card>
            <Row label="Sender" value={transfer.sender.name} />
            <Row label="Sender key" value={transfer.sender.transfer_key} mono />
            <Row label="Recipient" value={transfer.recipient.name} />
            <Row label="Recipient key" value={transfer.recipient.transfer_key} mono />
            <Row label="Posted" value={formatDateTime(transfer.created_at)} />
            <Row label="Reference" value={transfer.id} mono />
          </Card>
        </>
      ) : null}
    </Screen>
  );
}
