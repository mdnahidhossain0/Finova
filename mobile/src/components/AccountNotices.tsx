import { router } from 'expo-router';
import { useState } from 'react';

import { Banner, Button } from './ui';
import { ApiError } from '../api/client';
import { authApi } from '../api/endpoints';
import type { User } from '../api/types';

/** Explains why money actions are locked: unverified email or KYC not approved yet. */
export function AccountNotices({ user }: { user: User | null }) {
  const [sent, setSent] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (!user) return null;

  const resend = async () => {
    setBusy(true);
    try {
      const result = await authApi.resendVerification();
      setSent(result.already_verified ? 'Your email is already verified.' : 'Verification email sent. Check your inbox.');
    } catch (error) {
      setSent(error instanceof ApiError ? error.message : 'Could not send the email.');
    } finally {
      setBusy(false);
    }
  };

  const kyc = user.kyc;
  return (
    <>
      {!user.is_verified ? (
        <Banner
          tone="warning"
          title="Verify your email"
          message={sent ?? 'Open the link we emailed you to unlock transfers.'}
          action={<Button variant="secondary" label="Send the email again" onPress={resend} loading={busy} />}
        />
      ) : null}
      {kyc.enforced && !kyc.approved ? (
        <Banner
          tone={kyc.status === 'REJECTED' ? 'danger' : 'info'}
          title={kyc.status === 'PENDING' ? 'Identity review in progress' : 'Verify your identity'}
          message={
            kyc.status === 'PENDING'
              ? 'An administrator is reviewing your details. You can view your wallet meanwhile.'
              : kyc.status === 'REJECTED'
                ? `Your verification needs changes: ${kyc.rejection_reason}`
                : 'Your account is view-only until your identity is approved.'
          }
          action={kyc.can_submit ? <Button variant="secondary" label="Verify identity" onPress={() => router.push('/kyc')} /> : undefined}
        />
      ) : null}
    </>
  );
}
