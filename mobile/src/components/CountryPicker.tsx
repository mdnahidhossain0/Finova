import { useMemo, useState } from 'react';
import { FlatList, Modal, Pressable, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Button, Field, Txt } from './ui';
import type { Country } from '../api/types';
import { useAppTheme } from '../theme/ThemeProvider';
import { space, tap } from '../theme/tokens';

type Props = {
  visible: boolean;
  countries: Country[];
  selected: string;
  onSelect: (code: string) => void;
  onClose: () => void;
};

/** Searchable full-screen country list. */
export function CountryPicker({ visible, countries, selected, onSelect, onClose }: Props) {
  const { colors } = useAppTheme();
  const [query, setQuery] = useState('');
  const results = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return countries;
    return countries.filter((item) => item.name.toLowerCase().includes(needle) || item.code.toLowerCase() === needle);
  }, [countries, query]);

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
      <SafeAreaView style={[styles.fill, { backgroundColor: colors.bg }]}>
        <View style={styles.header}>
          <Field label="Search countries" value={query} onChangeText={setQuery} autoCorrect={false} autoFocus />
        </View>
        <FlatList
          data={results}
          keyExtractor={(item) => item.code}
          keyboardShouldPersistTaps="handled"
          renderItem={({ item }) => {
            const active = item.code === selected;
            return (
              <Pressable
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
                accessibilityLabel={`${item.name}, ${item.currency}`}
                onPress={() => onSelect(item.code)}
                style={({ pressed }) => [styles.row, { borderBottomColor: colors.border, opacity: pressed ? 0.7 : 1 }]}
              >
                <Txt style={[styles.name, active && { color: colors.accent }]}>{item.name}</Txt>
                <Txt tone="muted">{item.currency}</Txt>
              </Pressable>
            );
          }}
        />
        <View style={styles.footer}>
          <Button variant="secondary" label="Close" onPress={onClose} />
        </View>
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  header: { padding: space.lg },
  row: { minHeight: tap + 8, paddingHorizontal: space.lg, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderBottomWidth: StyleSheet.hairlineWidth },
  name: { fontWeight: '500', flex: 1 },
  footer: { padding: space.lg },
});
