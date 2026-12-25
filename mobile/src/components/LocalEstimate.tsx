import { Linking, Pressable, StyleSheet } from 'react-native';

import { Txt } from './ui';
import type { Money } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { formatDateTime, localEstimate } from '../utils/format';

/** "about 1,234.50 BDT" under a USD/USDT amount, based on the user's country. */
export function LocalEstimate({ amount, style }: { amount: Pick<Money, 'minor' | 'currency'> | null | undefined; style?: object }) {
  const { user } = useAuth();
  const local = user?.local_currency;
  if (!local || !amount || !['USD', 'USDT'].includes(amount.currency)) return null;
  const text = localEstimate(amount.minor, local.per_usd, local.currency, local.digits);
  if (!text) return null;
  return (
    <Txt tone="muted" style={[styles.estimate, style]} accessibilityLabel={`About ${text}`}>
      about {text}
    </Txt>
  );
}

/** Required credit for the open-access exchange rates, shown wherever estimates appear. */
export function RatesAttribution() {
  const { user } = useAuth();
  const local = user?.local_currency;
  if (!local) return null;
  return (
    <Pressable accessibilityRole="link" onPress={() => Linking.openURL(local.attribution.url)}>
      <Txt tone="muted" style={styles.attribution}>
        Local amounts are estimates in {local.currency}. {local.attribution.text} · updated {formatDateTime(local.updated_at)}
      </Txt>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  estimate: { fontSize: 13, lineHeight: 18 },
  attribution: { fontSize: 11, lineHeight: 16, textAlign: 'center', textDecorationLine: 'underline' },
});
