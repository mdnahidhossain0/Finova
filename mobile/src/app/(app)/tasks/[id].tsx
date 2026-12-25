import { useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { ApiError } from '../../../api/client';
import { tasksApi } from '../../../api/endpoints';
import type { TaskDetail as Detail } from '../../../api/types';
import { PasswordConfirm } from '../../../components/PasswordConfirm';
import { TextPrompt } from '../../../components/TextPrompt';
import { Banner, Button, Card, ErrorBanner, Field, ListItem, Loading, Pill, Row, Screen, Section, Title, Txt, statusTone } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';
import { codeLabel, formatDateTime, normalizeAmount } from '../../../utils/format';

type Verdict = 'PASS' | 'FAIL' | 'INCONCLUSIVE';
type Sheet = null | 'fund' | 'release' | 'dispute' | 'submit' | { verdict: Verdict };

export default function TaskDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const taskId = String(id);
  const resource = useResource(() => tasksApi.get(taskId), [taskId]);
  const [sheet, setSheet] = useState<Sheet>(null);
  const [sheetError, setSheetError] = useState<string | undefined>();
  const [amount, setAmount] = useState('');
  const [amountError, setAmountError] = useState<string | undefined>();
  const data = resource.data;

  const close = () => {
    setSheet(null);
    setSheetError(undefined);
  };

  /** Run an action from a sheet; keep the sheet open with the server's message on failure. */
  const act = async (action: () => Promise<Detail>) => {
    setSheetError(undefined);
    try {
      resource.setData(await action());
      close();
    } catch (err) {
      setSheetError(err instanceof ApiError ? (Object.values(err.fields)[0]?.[0] ?? err.message) : 'That did not work. Try again.');
      throw err;
    }
  };

  const startFunding = () => {
    const normalized = normalizeAmount(amount);
    if (!normalized) {
      setAmountError('Enter an amount like 25.00.');
      return;
    }
    setAmountError(undefined);
    setAmount(normalized);
    setSheet('fund');
  };

  if (!data) {
    return (
      <Screen onRefresh={resource.refresh} refreshing={resource.refreshing}>
        <ErrorBanner error={resource.error} onRetry={resource.refresh} />
        {resource.loading ? <Loading /> : null}
      </Screen>
    );
  }

  const { task, policy, payment, verification, can } = data;
  return (
    <Screen onRefresh={resource.refresh} refreshing={resource.refreshing}>
      <Title>{task.title}</Title>
      <Pill label={codeLabel(task.status)} tone={statusTone(task.status)} />
      <Card>
        <Row label="Owner" value={`${task.owner.name} (${task.owner.transfer_key})`} />
        <Row label="Worker" value={`${task.worker.name} (${task.worker.transfer_key})`} />
        <Row label="Deadline" value={formatDateTime(task.deadline)} />
        {policy ? <Row label="Budget" value={`${policy.budget.display} ${policy.budget.currency}`} /> : null}
        {payment ? <Row label="Payment" value={`${payment.amount.display} ${payment.amount.currency} · ${codeLabel(payment.status)}`} /> : <Row label="Payment" value="Not funded" />}
        {verification ? <Row label="Verification" value={`${codeLabel(verification.verdict)}${verification.notes ? ` · ${verification.notes}` : ''}`} /> : null}
        {payment?.dispute_reason ? <Row label="Dispute reason" value={payment.dispute_reason} /> : null}
      </Card>

      <Section title="Acceptance criteria">
        {data.criteria.map((item) => <Txt key={item.description}>{`• ${item.description}`}</Txt>)}
      </Section>

      {data.artifacts.length > 0 ? (
        <Section title="Submitted work">
          {data.artifacts.map((artifact) => (
            <Card key={artifact.id}>
              {artifact.text ? <Txt selectable>{artifact.text}</Txt> : null}
              {artifact.file_name ? <Txt tone="muted">File: {artifact.file_name} (view on the web)</Txt> : null}
              <Txt tone="muted" style={styles.small}>{formatDateTime(artifact.created_at)}</Txt>
            </Card>
          ))}
        </Section>
      ) : null}

      {can.fund ? (
        <Section title="Fund this task">
          <Txt tone="muted">Reserves USDT from your wallet for the worker. It is paid only when you release it.</Txt>
          <Field label="Amount (USDT)" value={amount} onChangeText={setAmount} keyboardType="decimal-pad" placeholder="0.00" error={amountError} />
          <Button label="Reserve funds" onPress={startFunding} />
        </Section>
      ) : null}
      {can.submit ? <Button label="Submit work" onPress={() => setSheet('submit')} /> : null}
      {can.verify ? (
        <Section title="Check the result">
          <View style={styles.row}>
            {(['PASS', 'FAIL', 'INCONCLUSIVE'] as const).map((verdict) => (
              <View key={verdict} style={styles.flex}>
                <Button variant={verdict === 'PASS' ? 'primary' : 'secondary'} label={codeLabel(verdict)} onPress={() => setSheet({ verdict })} />
              </View>
            ))}
          </View>
        </Section>
      ) : null}
      {can.release ? (
        <>
          <Banner tone="info" message="The result passed your check. Releasing pays the worker and cannot be undone." />
          <Button label="Release payment" onPress={() => setSheet('release')} />
        </>
      ) : null}
      {can.dispute ? <Button variant="danger" label="Open dispute" onPress={() => setSheet('dispute')} /> : null}

      {data.activity.length > 0 ? (
        <Section title="Activity">
          {data.activity.map((event) => (
            <ListItem key={event.id} title={codeLabel(event.action)} subtitle={formatDateTime(event.created_at)} trailing={<Pill label={codeLabel(event.outcome)} tone={statusTone(event.outcome)} />} />
          ))}
        </Section>
      ) : null}

      <PasswordConfirm
        visible={sheet === 'fund'}
        title="Confirm funding"
        summary={`Reserve ${amount} USDT for ${task.worker.name}.`}
        confirmLabel="Reserve funds"
        onConfirm={(password) => act(() => tasksApi.fund(taskId, amount, password))}
        onCancel={close}
        error={sheetError}
      />
      <PasswordConfirm
        visible={sheet === 'release'}
        title="Confirm release"
        summary={payment ? `Pay ${payment.amount.display} USDT to ${task.worker.name}.` : ''}
        confirmLabel="Release payment"
        onConfirm={(password) => act(() => tasksApi.release(taskId, password))}
        onCancel={close}
        error={sheetError}
      />
      <TextPrompt
        visible={sheet === 'submit'}
        title="Submit work"
        label="Your deliverable"
        multiline
        maxLength={20000}
        confirmLabel="Submit"
        error={sheetError}
        onSubmit={(text) => act(() => tasksApi.submit(taskId, text))}
        onCancel={close}
      />
      <TextPrompt
        visible={typeof sheet === 'object' && sheet !== null}
        title={typeof sheet === 'object' && sheet ? `Record ${codeLabel(sheet.verdict).toLowerCase()}` : ''}
        label="Notes"
        multiline
        maxLength={1000}
        confirmLabel="Save result"
        error={sheetError}
        onSubmit={(notes) => act(() => tasksApi.verify(taskId, typeof sheet === 'object' && sheet ? sheet.verdict : 'INCONCLUSIVE', notes))}
        onCancel={close}
      />
      <TextPrompt
        visible={sheet === 'dispute'}
        title="Open dispute"
        label="Reason"
        multiline
        maxLength={240}
        confirmLabel="Open dispute"
        error={sheetError}
        onSubmit={(reason) => act(() => tasksApi.dispute(taskId, reason))}
        onCancel={close}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  small: { fontSize: 12 },
  row: { flexDirection: 'row', gap: 8 },
  flex: { flex: 1 },
});
