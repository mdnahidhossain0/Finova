import { StyleSheet, View } from 'react-native';

import { Section, Txt } from './ui';

/** A titled list of plain-text items, with an empty-state line. */
export function BulletList({ title, items, empty = 'None recorded.' }: { title: string; items: string[] | undefined; empty?: string }) {
  return (
    <Section title={title}>
      {items && items.length > 0 ? (
        <View style={styles.list}>
          {items.map((item, index) => (
            <Txt key={`${index}-${item.slice(0, 20)}`} selectable>{`• ${item}`}</Txt>
          ))}
        </View>
      ) : (
        <Txt tone="muted">{empty}</Txt>
      )}
    </Section>
  );
}

const styles = StyleSheet.create({ list: { gap: 6 } });
