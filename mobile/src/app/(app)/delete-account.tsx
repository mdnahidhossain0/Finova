import { useState } from 'react';

import { ApiError } from '../../api/client';
import { accountApi } from '../../api/endpoints';
import { useAuth } from '../../auth/AuthProvider';
import { PasswordConfirm } from '../../components/PasswordConfirm';
import { Banner, Button, Screen, Title, Txt } from '../../components/ui';

export default function DeleteAccount() {
  const { endSession } = useAuth();
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | undefined>();

  const remove = async (password: string) => {
    setError(undefined);
    try {
      await accountApi.deleteAccount(password);
      setConfirming(false);
      await endSession('Your account was deleted.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not delete the account.');
      throw err;
    }
  };

  return (
    <Screen>
      <Title>Delete your account</Title>
      <Banner
        tone="danger"
        message="This removes sign-in access, your profile and your assistant conversations, and signs out every device. Ledger and transfer records are kept in pseudonymized form. This cannot be undone."
      />
      <Txt tone="muted">Move any remaining USDT out first. Balances left in a deleted account cannot be reached.</Txt>
      <Button label="Delete account" variant="danger" onPress={() => setConfirming(true)} />
      <PasswordConfirm
        visible={confirming}
        title="Delete account"
        summary="Enter your password to permanently delete your Finova account."
        confirmLabel="Delete permanently"
        onConfirm={remove}
        onCancel={() => setConfirming(false)}
        error={error}
      />
    </Screen>
  );
}
