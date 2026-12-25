import { router } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, Switch, View } from 'react-native';

import { ApiError } from '../../api/client';
import { custodyApi } from '../../api/endpoints';
import type { WithdrawalPreview } from '../../api/types';
import { LocalEstimate, RatesAttribution } from '../../components/LocalEstimate';
import { PasswordConfirm } from '../../components/PasswordConfirm';
import { Banner, Button, Card, Empty, ErrorBanner, Field, ListItem, Loading, Pill, Row, Screen, Section, Txt, statusTone } from '../../components/ui';
import { useResource } from '../../hooks/useResource';
import { useAppTheme } from '../../theme/ThemeProvider';
import { formatDateTime, normalizeAmount, shortAddress } from '../../utils/format';

export default function SendUsdt() {
  const { colors } = useAppTheme();
  const overview = useResource(() => custodyApi.overview());
  const history = useResource(() => custodyApi.withdrawals(1));
  const [network, setNetwork] = useState<'TON' | 'POLYGON'>('POLYGON');
  const [destination, setDestination] = useState('');
  const [amount, setAmount] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<WithdrawalPreview | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [confirmError, setConfirmError] = useState<string | undefined>();

  const review = async () => {
    const normalized = normalizeAmount(amount);
    if (!normalized) {
      setError(new ApiError(400, 'validation_error', '', { amount: ['Enter an amount like 12.50.'] }));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setPreview(await custodyApi.previewWithdrawal({ network, destination: destination.trim(), amount: normalized, confirm_network: confirmed }));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, 'unknown', 'Could not check this address.'));
    } finally {
      setBusy(false);
    }
  };

  const confirm = async (password: string) => {
    if (!preview?.draft_token) return;
    setConfirmError(undefined);
    try {
      const { withdrawal } = await custodyApi.confirmWithdrawal(preview.draft_token, password);
      setConfirming(false);
      router.replace({ pathname: '/withdrawal/[id]', params: { id: withdrawal.id } });
    } catch (err) {
      setConfirmError(err instanceof ApiError ? err.message : 'The withdrawal could not be requested.');
      throw err;
    }
  };

  const data = overview.data;
  const selected = data?.networks.find((item) => item.code === network);

  if (preview) {
    const blocked = preview.assessment.status !== 'PASS';
    return (
      <Screen>
        <Card>
          <Row label="Network" value={selected?.name ?? network} />
          <Row label="To address" value={destination.trim()} mono />
          <Row label="Amount" value={`${preview.amount.display} USDT`} />
          <Row label="Finova fee" value={`${preview.fee.display} USDT`} />
          <Row label="Total from your wallet" value={`${preview.total.display} USDT`} />
          <LocalEstimate amount={preview.total} />
        </Card>
        <Section title="Safety checks">
          {preview.assessment.findings.length === 0 ? <Txt tone="accent">No problems found with this address.</Txt> : null}
          {preview.assessment.findings.map((finding) => (
            <Banner key={finding.title} tone={finding.severity === 'BLOCK' ? 'danger' : 'warning'} title={finding.title} message={finding.detail} />
          ))}
        </Section>
        {!preview.custody_ready ? <Banner tone="info" message="Sending on this network is not available yet. The address was checked, but no funds can move." /> : null}
        {preview.draft_token ? (
          <>
            <Txt tone="warning">Blockchain transfers cannot be reversed. Funds sent to the wrong network or address can be lost.</Txt>
            <Button label="Confirm and send" onPress={() => setConfirming(true)} />
          </>
        ) : blocked ? (
          <Txt tone="danger">This withdrawal cannot continue. Fix the problems above.</Txt>
        ) : null}
        <Button label="Edit details" variant="secondary" onPress={() => setPreview(null)} />
        <RatesAttribution />
        <PasswordConfirm
          visible={confirming}
          title="Confirm withdrawal"
          summary={`Send ${preview.amount.display} USDT on ${selected?.name ?? network} to ${shortAddress(destination.trim())}.`}
          confirmLabel="Send now"
          onConfirm={confirm}
          onCancel={() => setConfirming(false)}
          error={confirmError}
        />
      </Screen>
    );
  }

  return (
    <Screen onRefresh={() => { overview.refresh(); history.refresh(); }} refreshing={overview.refreshing}>
      <ErrorBanner error={overview.error} onRetry={overview.refresh} />
      {overview.loading ? <Loading /> : null}
      {data && !data.enabled ? (
        <Banner tone="info" title="On-chain sending is not available yet" message="Sending USDT to outside wallets opens once custody is set up. You can still check an address here." />
      ) : null}
      {data ? (
        <>
          <Txt style={styles.label}>Network</Txt>
          <View style={styles.row}>
            {data.networks.map((item) => (
              <View key={item.code} style={styles.flex}>
                <Button label={item.name} variant={network === item.code ? 'primary' : 'secondary'} onPress={() => setNetwork(item.code)} />
              </View>
            ))}
          </View>
          {selected ? <Txt tone="warning">{selected.warning}</Txt> : null}
          {error && Object.keys(error.fields).length === 0 ? <Banner tone="danger" message={error.message} /> : null}
          <Field
            label="Recipient address"
            value={destination}
            onChangeText={setDestination}
            autoCapitalize="none"
            autoCorrect={false}
            hint={selected?.address_format}
            error={error?.fieldError('destination') ?? error?.fieldError('network')}
          />
          <Field
            label="Amount (USDT)"
            value={amount}
            onChangeText={setAmount}
            keyboardType="decimal-pad"
            placeholder="0.00"
            hint={`Minimum ${data.minimum_withdrawal.display} USDT. Finova fee ${data.withdrawal_fee.display} USDT.`}
            error={error?.fieldError('amount')}
          />
          <View style={styles.consent}>
            <Switch value={confirmed} onValueChange={setConfirmed} trackColor={{ true: colors.accent }} accessibilityLabel="Recipient accepts USDT on this network" />
            <Txt style={styles.flex}>I confirmed the recipient accepts USDT on {selected?.name ?? 'this network'}.</Txt>
          </View>
          {error?.fieldError('confirm_network') ? <Txt tone="danger">{error.fieldError('confirm_network')}</Txt> : null}
          <Button label="Check address" onPress={review} loading={busy} />
        </>
      ) : null}
      <Section title="Recent withdrawals">
        <ErrorBanner error={history.error} />
        {history.data?.results.length === 0 ? <Empty title="No withdrawals yet" /> : null}
        {history.data?.results.map((item) => (
          <ListItem
            key={item.id}
            title={`${item.amount.display} USDT on ${item.network}`}
            subtitle={`${shortAddress(item.destination)} · ${formatDateTime(item.created_at)}`}
            onPress={() => router.push({ pathname: '/withdrawal/[id]', params: { id: item.id } })}
            trailing={<Pill label={item.status_label} tone={statusTone(item.status)} />}
          />
        ))}
      </Section>
    </Screen>
  );
}

const styles = StyleSheet.create({
  label: { fontWeight: '600' },
  row: { flexDirection: 'row', gap: 8 },
  flex: { flex: 1 },
  consent: { flexDirection: 'row', gap: 12, alignItems: 'center' },
});
