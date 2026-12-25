import { useState } from 'react';

import { ApiError } from '../../api/client';
import { authApi } from '../../api/endpoints';
import { useAuth } from '../../auth/AuthProvider';
import { Banner, Button, Empty, ErrorBanner, ListItem, Loading, Screen, Txt } from '../../components/ui';
import { useResource } from '../../hooks/useResource';
import { formatDateTime } from '../../utils/format';

export default function Sessions() {
  const { signOut } = useAuth();
  const resource = useResource(() => authApi.sessions());
  const [error, setError] = useState<string | null>(null);

  const revoke = async (id: string) => {
    setError(null);
    try {
      await authApi.revokeSession(id);
      resource.refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not sign out that device.');
    }
  };

  return (
    <Screen onRefresh={resource.refresh} refreshing={resource.refreshing}>
      <Txt tone="muted">Devices signed in to your Finova account with the mobile app. Changing your password signs out all of them.</Txt>
      {error ? <Banner tone="danger" message={error} /> : null}
      <ErrorBanner error={resource.error} onRetry={resource.refresh} />
      {resource.loading ? <Loading /> : null}
      {resource.data?.results.length === 0 ? <Empty title="No devices" /> : null}
      {resource.data?.results.map((session) => (
        <ListItem
          key={session.id}
          title={`${session.device_name || 'Unknown device'}${session.current ? ' (this device)' : ''}`}
          subtitle={`Signed in ${formatDateTime(session.created_at)} · Last used ${formatDateTime(session.last_used_at)}`}
          trailing={
            session.current ? (
              <Button variant="secondary" label="Sign out" onPress={signOut} />
            ) : (
              <Button variant="secondary" label="Remove" onPress={() => revoke(session.id)} accessibilityHint="Signs this device out" />
            )
          }
        />
      ))}
    </Screen>
  );
}
