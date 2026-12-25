import { router } from 'expo-router';
import { useState } from 'react';

import { ApiError } from '../../../api/client';
import { requestsApi } from '../../../api/endpoints';
import { Banner, Button, Field, Screen, Txt } from '../../../components/ui';
import { normalizeAmount } from '../../../utils/format';

export default function NewRequest() {
  const [payerKey, setPayerKey] = useState('');
  const [amount, setAmount] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    const normalized = normalizeAmount(amount);
    if (!normalized) {
      setError(new ApiError(400, 'validation_error', '', { amount: ['Enter an amount like 12.50.'] }));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const { money_request } = await requestsApi.create(payerKey.trim(), normalized, note.trim());
      router.replace({ pathname: '/request/[id]', params: { id: money_request.id } });
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, 'unknown', 'Could not send the request.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      <Txt tone="muted">Ask another Finova user to pay you in USDT. They confirm with their password, and the request expires after 7 days.</Txt>
      {error && Object.keys(error.fields).length === 0 ? <Banner tone="danger" message={error.message} /> : null}
      <Field label="Payer transfer key" value={payerKey} onChangeText={setPayerKey} autoCapitalize="characters" autoCorrect={false} placeholder="AW-..." error={error?.fieldError('payer_key')} />
      <Field label="Amount (USDT)" value={amount} onChangeText={setAmount} keyboardType="decimal-pad" placeholder="0.00" error={error?.fieldError('amount')} />
      <Field label="Note (optional)" value={note} onChangeText={setNote} maxLength={240} multiline error={error?.fieldError('note')} />
      <Button label="Send request" onPress={submit} loading={busy} />
    </Screen>
  );
}
