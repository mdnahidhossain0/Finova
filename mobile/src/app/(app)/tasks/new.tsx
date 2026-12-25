import { router } from 'expo-router';
import { useState } from 'react';
import { StyleSheet } from 'react-native';

import { ApiError } from '../../../api/client';
import { tasksApi } from '../../../api/endpoints';
import { Banner, Button, Field, Screen, Txt } from '../../../components/ui';
import { normalizeAmount } from '../../../utils/format';

type Form = {
  worker_key: string;
  title: string;
  deadline: string;
  budget: string;
  allowed_tools: string;
  allowed_actions: string;
  acceptance_criteria: string;
};

const DEADLINE = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/;

export default function NewTask() {
  const [form, setForm] = useState<Form>({ worker_key: '', title: '', deadline: '', budget: '', allowed_tools: '', allowed_actions: '', acceptance_criteria: '' });
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof Form) => (value: string) => setForm((current) => ({ ...current, [key]: value }));

  const submit = async () => {
    const budget = normalizeAmount(form.budget);
    const fields: Record<string, string[]> = {};
    if (!budget) fields.budget = ['Enter an amount like 25.00.'];
    if (!DEADLINE.test(form.deadline.trim())) fields.deadline = ['Use YYYY-MM-DD HH:MM, for example 2026-12-31 17:00.'];
    if (Object.keys(fields).length) {
      setError(new ApiError(400, 'validation_error', '', fields));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await tasksApi.create({
        ...form,
        worker_key: form.worker_key.trim(),
        budget: budget!,
        // The server reads the deadline in UTC, like the web form.
        deadline: form.deadline.trim().replace(' ', 'T'),
      });
      router.replace({ pathname: '/tasks/[id]', params: { id: result.task.id } });
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, 'unknown', 'Could not create the task.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      <Txt tone="muted">Creating a task does not move money. You fund it next, and release the payment only after the result passes your check.</Txt>
      {error && Object.keys(error.fields).length === 0 ? <Banner tone="danger" message={error.message} /> : null}
      <Field label="Worker transfer key" value={form.worker_key} onChangeText={set('worker_key')} autoCapitalize="characters" autoCorrect={false} placeholder="AW-..." error={error?.fieldError('worker_key')} />
      <Field label="Title" value={form.title} onChangeText={set('title')} maxLength={160} error={error?.fieldError('title')} />
      <Field label="Deadline (UTC)" value={form.deadline} onChangeText={set('deadline')} placeholder="2026-12-31 17:00" keyboardType="numbers-and-punctuation" error={error?.fieldError('deadline')} />
      <Field label="Budget (USDT)" value={form.budget} onChangeText={set('budget')} keyboardType="decimal-pad" placeholder="0.00" error={error?.fieldError('budget') ?? error?.fieldError('currency')} />
      <Field label="Allowed tools" value={form.allowed_tools} onChangeText={set('allowed_tools')} autoCapitalize="none" hint="Comma-separated, for example catalog.search" error={error?.fieldError('allowed_tools')} />
      <Field label="Allowed actions" value={form.allowed_actions} onChangeText={set('allowed_actions')} autoCapitalize="none" hint="Comma-separated, for example purchase" error={error?.fieldError('allowed_actions')} />
      <Field
        label="Acceptance criteria"
        value={form.acceptance_criteria}
        onChangeText={set('acceptance_criteria')}
        multiline
        hint="One required criterion per line."
        error={error?.fieldError('acceptance_criteria')}
        style={styles.multiline}
      />
      <Button label="Create task" onPress={submit} loading={busy} />
    </Screen>
  );
}

const styles = StyleSheet.create({ multiline: { minHeight: 110, paddingTop: 10, textAlignVertical: 'top' } });
