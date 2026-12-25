import { Redirect } from 'expo-router';

import { useAuth } from '../auth/AuthProvider';

/** Entry route: send the user to the wallet or to sign-in. Deep links to other routes skip this. */
export default function Index() {
  const { status } = useAuth();
  if (status === 'loading') return null;
  return <Redirect href={status === 'signedIn' ? '/wallet' : '/sign-in'} />;
}
