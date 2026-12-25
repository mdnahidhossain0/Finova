import { router } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { LocalEstimate } from './LocalEstimate';
import { Button, Card, Txt } from './ui';
import { ApiError } from '../api/client';
import { shoppingApi } from '../api/endpoints';
import type { CatalogItem } from '../api/types';
import { formatDateTime } from '../utils/format';

/** One catalog product with a quantity stepper and "Create proposal". No money moves here. */
export function ProductRow({ item, disabled }: { item: CatalogItem; disabled?: boolean }) {
  const [quantity, setQuantity] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const propose = async () => {
    setBusy(true);
    setError(null);
    try {
      const { proposal } = await shoppingApi.propose(item.id, quantity);
      router.push({ pathname: '/shop/proposal/[id]', params: { id: proposal.id } });
    } catch (err) {
      setError(err instanceof ApiError ? (err.fieldError('quantity') ?? err.message) : 'Could not create the proposal.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <Txt style={styles.title}>{item.title}</Txt>
      <Txt tone="muted">{[item.seller, item.variant].filter(Boolean).join(' · ')}</Txt>
      <Txt style={styles.price}>{`${item.price.display} ${item.price.currency}`}</Txt>
      <LocalEstimate amount={item.price} />
      <Txt tone="muted" style={styles.small}>Price observed {formatDateTime(item.observed_at)}</Txt>
      <View style={styles.row}>
        <View style={styles.step}>
          <Button variant="secondary" label="-" onPress={() => setQuantity((value) => Math.max(1, value - 1))} accessibilityHint="Decrease quantity" />
        </View>
        <Txt style={styles.quantity} accessibilityLabel={`Quantity ${quantity}`}>{quantity}</Txt>
        <View style={styles.step}>
          <Button variant="secondary" label="+" onPress={() => setQuantity((value) => Math.min(100, value + 1))} accessibilityHint="Increase quantity" />
        </View>
        <View style={styles.flex}>
          <Button label="Create proposal" onPress={propose} loading={busy} disabled={disabled} />
        </View>
      </View>
      {error ? <Txt tone="danger">{error}</Txt> : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  title: { fontWeight: '700', fontSize: 16 },
  price: { fontWeight: '700' },
  small: { fontSize: 12 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  step: { width: 48 },
  quantity: { minWidth: 28, textAlign: 'center', fontWeight: '700' },
  flex: { flex: 1 },
});
