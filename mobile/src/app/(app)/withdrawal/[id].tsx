import { useLocalSearchParams } from 'expo-router';

import { custodyApi } from '../../../api/endpoints';
import { Card, ErrorBanner, Loading, Pill, Row, Screen, Title, statusTone } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';
import { formatDateTime } from '../../../utils/format';

export default function WithdrawalDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data, error, loading, refresh, refreshing } = useResource(() => custodyApi.withdrawal(String(id)), [id]);
  const item = data?.withdrawal;
  return (
    <Screen onRefresh={refresh} refreshing={refreshing}>
      <ErrorBanner error={error} onRetry={refresh} />
      {loading ? <Loading /> : null}
      {item ? (
        <>
          <Title>{item.amount.display} USDT</Title>
          <Pill label={item.status_label} tone={statusTone(item.status)} />
          <Card>
            <Row label="Network" value={item.network} />
            <Row label="To address" value={item.destination} mono />
            <Row label="Fee" value={`${item.fee.display} USDT`} />
            <Row label="Total" value={`${item.total.display} USDT`} />
            {item.tx_hash ? <Row label="Transaction hash" value={item.tx_hash} mono /> : null}
            {item.failure_reason ? <Row label="Reason" value={item.failure_reason} /> : null}
            <Row label="Requested" value={formatDateTime(item.created_at)} />
            <Row label="Updated" value={formatDateTime(item.updated_at)} />
          </Card>
        </>
      ) : null}
    </Screen>
  );
}
