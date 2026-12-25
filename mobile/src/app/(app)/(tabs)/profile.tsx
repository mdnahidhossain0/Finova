import * as Clipboard from 'expo-clipboard';
import { router } from 'expo-router';
import { useState } from 'react';

import { useAuth } from '../../../auth/AuthProvider';
import { Button, Card, Eyebrow, ListItem, Row, Screen, Section, Title, Txt } from '../../../components/ui';
import { APP_VARIANT, APP_VERSION } from '../../../config';

const KYC_LABEL = { NOT_SUBMITTED: 'Not submitted', PENDING: 'Pending review', APPROVED: 'Approved', REJECTED: 'Needs changes' } as const;

export default function Profile() {
  const { user, signOut, refreshUser } = useAuth();
  const [copied, setCopied] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  if (!user) return null;

  const copyKey = async () => {
    await Clipboard.setStringAsync(user.transfer_key);
    setCopied(true);
  };

  const refresh = async () => {
    setRefreshing(true);
    await refreshUser().catch(() => undefined);
    setRefreshing(false);
  };

  return (
    <Screen onRefresh={refresh} refreshing={refreshing}>
      <Eyebrow>Account</Eyebrow>
      <Title>{user.public_name}</Title>
      <Card>
        <Row label="Email" value={`${user.email}${user.is_verified ? '' : ' (not verified)'}`} />
        <Row label="Your transfer key" value={user.transfer_key} mono />
        <Button variant="secondary" label={copied ? 'Copied' : 'Copy transfer key'} onPress={copyKey} accessibilityHint="Copies your key so others can send you USDT" />
        <Row label="Country" value={user.country_name || 'Not set'} />
        <Row label="Identity verification" value={user.kyc.enforced ? KYC_LABEL[user.kyc.status] : 'Not required'} />
      </Card>
      <Section title="Settings">
        <ListItem title="Profile settings" subtitle="Name, country and timezone" onPress={() => router.push('/edit-profile')} />
        <ListItem title="Identity verification" subtitle={KYC_LABEL[user.kyc.status]} onPress={() => router.push('/kyc')} />
        <ListItem title="Signed-in devices" subtitle="See and sign out other devices" onPress={() => router.push('/sessions')} />
        <ListItem title="Ledger history" onPress={() => router.push('/ledger')} />
        <ListItem title="Delete account" subtitle="Remove access and optional profile data" onPress={() => router.push('/delete-account')} />
      </Section>
      <Button label="Sign out" variant="secondary" onPress={signOut} />
      <Txt tone="muted" style={{ textAlign: 'center', fontSize: 12 }}>
        Finova {APP_VERSION}
        {APP_VARIANT === 'production' ? '' : ` (${APP_VARIANT})`}
      </Txt>
    </Screen>
  );
}
