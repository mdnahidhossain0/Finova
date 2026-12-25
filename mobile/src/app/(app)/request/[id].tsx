import { useLocalSearchParams } from 'expo-router';
import { useState } from 'react';

import { ApiError } from '../../../api/client';
import { requestsApi } from '../../../api/endpoints';
import { LocalEstimate, RatesAttribution } from '../../../components/LocalEstimate';
import { PasswordConfirm } from '../../../components/PasswordConfirm';
import { Banner, Button, Card, ErrorBanner, Loading, Pill, Row, Screen, Title, Txt, statusTone } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';
import { formatDateTime } from '../../../utils/format';

export default function RequestDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const resource = useResource(() => requestsApi.get(String(id)), [id]);
  const [confirming, setConfirming] = useState(false);
  const [confirmError, setConfirmError] = useState<string | undefined>();
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState<'decline' | 'cancel' | null>(null);
  const item = resource.data?.money_request;

  const act = async (kind: 'decline' | 'cancel') => {
    setBusy(kind);
    setActionError(null);
    try {
      const result = kind === 'decline' ? await requestsApi.decline(String(id)) : await requestsApi.cancel(String(id));
      resource.setData(result);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'That did not work. Try again.');
    } finally {
      setBusy(null);
    }
  };

  const accept = async (password: string) => {
    setConfirmError(undefined);
    try {
      resource.setData(await requestsApi.accept(String(id), password));
      setConfirming(false);
    } catch (err) {
      setConfirmError(err instanceof ApiError ? err.message : 'Payment failed.');
      throw err;
    }
  };

  return (
    <Screen onRefresh={resource.refresh} refreshing={resource.refreshing}>
      <ErrorBanner error={resource.error} onRetry={resource.refresh} />
      {resource.loading ? <Loading /> : null}
      {item ? (
        <>
          <Title>{item.amount.display} USDT</Title>
          <LocalEstimate amount={item.amount} />
          <Pill label={item.status} tone={statusTone(item.status)} />
          {actionError ? <Banner tone="danger" message={actionError} /> : null}
          <Card>
            <Row label="Requested by" value={`${item.requester.name} (${item.requester.transfer_key})`} />
            <Row label="Payer" value={`${item.payer.name} (${item.payer.transfer_key})`} />
            {item.note ? <Row label="Note" value={item.note} /> : null}
            <Row label="Created" value={formatDateTime(item.created_at)} />
            <Row label={item.status === 'PENDING' ? 'Expires' : 'Responded'} value={formatDateTime(item.status === 'PENDING' ? item.expires_at : item.responded_at)} />
          </Card>
          {item.can_respond ? (
            <>
              <Txt tone="muted">Paying sends USDT from your wallet right away and cannot be reversed.</Txt>
              <Button label={`Pay ${item.amount.display} USDT`} onPress={() => setConfirming(true)} />
              <Button label="Decline" variant="secondary" onPress={() => act('decline')} loading={busy === 'decline'} />
            </>
          ) : null}
          {item.can_cancel ? <Button label="Cancel request" variant="danger" onPress={() => act('cancel')} loading={busy === 'cancel'} /> : null}
          <RatesAttribution />
          <PasswordConfirm
            visible={confirming}
            title="Confirm payment"
            summary={`Pay ${item.amount.display} USDT to ${item.requester.name}.`}
            confirmLabel="Pay now"
            onConfirm={accept}
            onCancel={() => setConfirming(false)}
            error={confirmError}
          />
        </>
      ) : null}
    </Screen>
  );
}
