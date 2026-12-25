import { useState } from 'react';

import { ApiError } from '../../api/client';
import { authApi } from '../../api/endpoints';
import { Banner, Button, Field, Screen, Txt } from '../../components/ui';
import { isEmail } from '../../utils/format';

export default function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!isEmail(email)) {
      setError('Enter the email address you signed up with.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setDone((await authApi.passwordReset(email.trim())).detail);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not send the reset link. Try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen edges={['bottom', 'left', 'right']}>
      <Txt tone="muted">Enter your email. If an account exists, we send a link to choose a new password. Changing it signs out every device.</Txt>
      {done ? <Banner tone="success" message={done} /> : null}
      {error ? <Banner tone="danger" message={error} /> : null}
      <Field
        label="Email address"
        value={email}
        onChangeText={setEmail}
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="email"
        keyboardType="email-address"
        textContentType="emailAddress"
      />
      <Button label="Send reset link" onPress={submit} loading={busy} />
    </Screen>
  );
}
