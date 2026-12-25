import { router } from 'expo-router';
import { useState } from 'react';

import { ApiError } from '../../../api/client';
import { walletApi } from '../../../api/endpoints';
import type { TransferDraft } from '../../../api/types';
import { LocalEstimate, RatesAttribution } from '../../../components/LocalEstimate';
import { PasswordConfirm } from '../../../components/PasswordConfirm';
import { Banner, Button, Card, Field, Row, Screen, Txt } from '../../../components/ui';
import { formatDateTime, formatMinor, normalizeAmount } from '../../../utils/format';

export default function NewTransfer() {
  const [recipientKey, setRecipientKey] = useState('');
  const [amount, setAmount] = useState('');
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState<TransferDraft | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [confirmError, setConfirmError] = useState<string | undefined>();

  const review = async () => {
    const normalized = normalizeAmount(amount);
    if (!normalized) {
      setError(new ApiError(400, 'validation_error', 'Check the highlighted fields.', { amount: ['Enter an amount like 12.50.'] }));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setDraft(await walletApi.previewTransfer(recipientKey.trim(), normalized));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, 'unknown', 'Could not check this transfer.'));
    } finally {
      setBusy(false);
    }
  };

  const confirm = async (password: string) => {
    if (!draft) return;
    setConfirmError(undefined);
    try {
      const { transfer } = await walletApi.confirmTransfer(draft.draft_token, password);
      setConfirming(false);
      router.replace({ pathname: '/transfer/[id]', params: { id: transfer.id } });
    } catch (err) {
      const apiError = err instanceof ApiError ? err : null;
      if (apiError && ['draft_expired', 'draft_invalid'].includes(apiError.code)) {
        setConfirming(false);
        setDraft(null);
        setError(apiError);
      } else {
        setConfirmError(apiError?.message ?? 'The transfer could not be sent.');
      }
      throw err;
    }
  };

  if (draft) {
    return (
      <Screen>
        <Card>
          <Txt tone="muted">Review before sending. Transfers between Finova users cannot be reversed.</Txt>
          <Row label="Recipient" value={draft.recipient.name} />
          <Row label="Transfer key" value={draft.recipient.transfer_key} mono />
          <Row label="Amount" value={`${draft.amount.display} ${draft.amount.currency}`} />
          <LocalEstimate amount={draft.amount} />
          <Row label="Available after" value={`${formatMinor(draft.available.minor - draft.amount.minor)} USDT`} />
          <Row label="Review expires" value={formatDateTime(draft.expires_at)} />
        </Card>
        <Button label="Confirm and send" onPress={() => setConfirming(true)} />
        <Button label="Edit details" variant="secondary" onPress={() => setDraft(null)} />
        <RatesAttribution />
        <PasswordConfirm
          visible={confirming}
          title="Confirm transfer"
          summary={`Send ${draft.amount.display} USDT to ${draft.recipient.name}.`}
          confirmLabel="Send now"
          onConfirm={confirm}
          onCancel={() => setConfirming(false)}
          error={confirmError}
        />
      </Screen>
    );
  }

  return (
    <Screen>
      <Txt tone="muted">Send USDT instantly to another Finova user with their transfer key. You can find yours on the Account tab.</Txt>
      {error && Object.keys(error.fields).length === 0 ? <Banner tone="danger" message={error.message} /> : null}
      <Field
        label="Recipient transfer key"
        value={recipientKey}
        onChangeText={setRecipientKey}
        autoCapitalize="characters"
        autoCorrect={false}
        placeholder="AW-..."
        error={error?.fieldError('recipient_key')}
      />
      <Field
        label="Amount (USDT)"
        value={amount}
        onChangeText={setAmount}
        keyboardType="decimal-pad"
        placeholder="0.00"
        error={error?.fieldError('amount') ?? error?.fieldError('currency')}
      />
      <Button label="Review transfer" onPress={review} loading={busy} />
    </Screen>
  );
}
