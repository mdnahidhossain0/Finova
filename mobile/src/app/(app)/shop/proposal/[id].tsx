import { useLocalSearchParams } from 'expo-router';
import { useState } from 'react';

import { ApiError } from '../../../../api/client';
import { shoppingApi } from '../../../../api/endpoints';
import { LocalEstimate, RatesAttribution } from '../../../../components/LocalEstimate';
import { Banner, Button, Card, ErrorBanner, Eyebrow, Loading, Pill, Row, Screen, Title, Txt, statusTone } from '../../../../components/ui';
import { useResource } from '../../../../hooks/useResource';
import { formatDateTime } from '../../../../utils/format';

export default function ProposalDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const resource = useResource(() => shoppingApi.proposal(String(id)), [id]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const proposal = resource.data?.proposal;

  const approve = async () => {
    if (!proposal) return;
    setBusy(true);
    setError(null);
    try {
      resource.setData(await shoppingApi.approve(proposal.id, proposal.fingerprint));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not approve.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen onRefresh={resource.refresh} refreshing={resource.refreshing}>
      <ErrorBanner error={resource.error} onRetry={resource.refresh} />
      {resource.loading ? <Loading /> : null}
      {proposal ? (
        <>
          <Eyebrow>Immutable proposal</Eyebrow>
          <Title>{proposal.title}</Title>
          <Pill label={proposal.status} tone={statusTone(proposal.status)} />
          {error ? <Banner tone="danger" message={error} /> : null}
          <Card>
            <Row label="Seller" value={proposal.seller} />
            <Row label="Variant" value={proposal.variant || 'Standard'} />
            <Row label="Quantity" value={String(proposal.quantity)} />
            <Row label="Unit price" value={`${proposal.unit_price.display} ${proposal.unit_price.currency}`} />
            <Row label="Total" value={`${proposal.total.display} ${proposal.total.currency}`} />
            <LocalEstimate amount={proposal.total} />
            <Row label="Expires" value={formatDateTime(proposal.expires_at)} />
          </Card>
          {proposal.status === 'PENDING' ? (
            <>
              <Txt tone="muted">Approving confirms these exact terms. The approval is rejected if anything changed.</Txt>
              <Button label="Approve exact terms" onPress={approve} loading={busy} />
            </>
          ) : null}
          {proposal.status === 'APPROVED' && !proposal.checkout_available ? (
            <Banner tone="warning" message="Checkout is unavailable until a production payment processor is configured." />
          ) : null}
          <RatesAttribution />
        </>
      ) : null}
    </Screen>
  );
}
