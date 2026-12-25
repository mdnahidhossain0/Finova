import { useEffect, useState, type ReactNode } from 'react';

import { Screen, Title, Txt } from './ui';
import { authApi } from '../api/endpoints';
import { APP_VERSION } from '../config';
import { compareVersions } from '../utils/format';

/**
 * Blocks the app when the backend says this version is too old (API_MIN_APP_VERSION).
 * If the check cannot reach the server, the app continues and screens handle errors.
 */
export function UpdateGate({ children }: { children: ReactNode }) {
  const [minimum, setMinimum] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    authApi
      .meta()
      .then((meta) => {
        if (active) setMinimum(meta.min_app_version);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  if (minimum && compareVersions(APP_VERSION, minimum) < 0) {
    return (
      <Screen scroll={false} edges={['top', 'bottom', 'left', 'right']}>
        <Title>Update Finova</Title>
        <Txt>This version ({APP_VERSION}) is no longer supported. Install the latest version from the store to keep using Finova.</Txt>
      </Screen>
    );
  }
  return <>{children}</>;
}
