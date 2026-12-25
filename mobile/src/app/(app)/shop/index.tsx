import { router } from 'expo-router';
import { useState } from 'react';
import { FlatList, StyleSheet, View } from 'react-native';

import { shoppingApi } from '../../../api/endpoints';
import type { CatalogItem } from '../../../api/types';
import { useAuth } from '../../../auth/AuthProvider';
import { RatesAttribution } from '../../../components/LocalEstimate';
import { ProductRow } from '../../../components/ProductRow';
import { Button, Empty, ErrorBanner, Field, Loading, Screen, Txt } from '../../../components/ui';
import { usePaged } from '../../../hooks/usePaged';

export default function Shop() {
  const { user } = useAuth();
  const [text, setText] = useState('');
  const [query, setQuery] = useState('');
  const list = usePaged<CatalogItem>((page) => shoppingApi.search(query, page), query);

  return (
    <Screen scroll={false}>
      <Txt tone="muted">Search approved catalogs. A proposal locks the exact item and price for 30 minutes so you can approve it.</Txt>
      <View style={styles.search}>
        <View style={styles.flex}>
          <Field label="Search products" value={text} onChangeText={setText} returnKeyType="search" onSubmitEditing={() => setQuery(text.trim())} maxLength={120} />
        </View>
        <View style={styles.button}>
          <Button label="Search" onPress={() => setQuery(text.trim())} />
        </View>
      </View>
      <Button variant="secondary" label="My proposals" onPress={() => router.push('/shop/proposals')} />
      <ErrorBanner error={list.error} onRetry={list.refresh} />
      {list.loading ? <Loading /> : null}
      <FlatList
        data={list.items}
        keyExtractor={(item) => String(item.id)}
        refreshing={list.refreshing}
        onRefresh={list.refresh}
        onEndReached={list.loadMore}
        contentContainerStyle={styles.list}
        ListEmptyComponent={list.loading ? undefined : <Empty title="No products found" message="Try another search." />}
        ListFooterComponent={
          <>
            {list.hasNext ? <Button variant="secondary" label="Load more" onPress={list.loadMore} loading={list.loadingMore} /> : null}
            <RatesAttribution />
          </>
        }
        renderItem={({ item }) => <ProductRow item={item} disabled={!user?.can_move_money} />}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  search: { flexDirection: 'row', alignItems: 'flex-end', gap: 8 },
  flex: { flex: 1 },
  button: { width: 96 },
  list: { gap: 12, paddingBottom: 16 },
});
