import { useState } from 'react';

import { ApiError } from '../../api/client';
import { useAuth } from '../../auth/AuthProvider';
import { Banner, Button, Field, Screen, Txt } from '../../components/ui';

type Form = { name: string; email: string; password: string; password_confirm: string };

export default function Register() {
  const { register } = useAuth();
  const [form, setForm] = useState<Form>({ name: '', email: '', password: '', password_confirm: '' });
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof Form) => (value: string) => setForm((current) => ({ ...current, [key]: value }));

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await register({ ...form, email: form.email.trim() });
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, 'unknown', 'Registration failed. Try again.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen edges={['bottom', 'left', 'right']}>
      <Txt tone="muted">We will email you a link to verify your address. Transfers unlock after verification and identity approval.</Txt>
      {error && Object.keys(error.fields).length === 0 ? <Banner tone="danger" message={error.message} /> : null}
      <Field label="Name" value={form.name} onChangeText={set('name')} autoComplete="name" textContentType="name" error={error?.fieldError('name')} />
      <Field
        label="Email address"
        value={form.email}
        onChangeText={set('email')}
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="email"
        keyboardType="email-address"
        textContentType="emailAddress"
        error={error?.fieldError('email')}
      />
      <Field
        label="Password"
        value={form.password}
        onChangeText={set('password')}
        secureTextEntry
        autoComplete="new-password"
        textContentType="newPassword"
        hint="At least 12 characters."
        error={error?.fieldError('password')}
      />
      <Field
        label="Repeat password"
        value={form.password_confirm}
        onChangeText={set('password_confirm')}
        secureTextEntry
        autoComplete="new-password"
        textContentType="newPassword"
        error={error?.fieldError('password_confirm')}
      />
      <Button label="Create account" onPress={submit} loading={busy} />
    </Screen>
  );
}
