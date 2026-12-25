import { useNetworkState } from 'expo-network';
import { StyleSheet, Text, View } from 'react-native';

import { useAppTheme } from '../theme/ThemeProvider';

/** Shown when the device reports no connection. Screens keep their last loaded data. */
export function OfflineBanner() {
  const { colors } = useAppTheme();
  const network = useNetworkState();
  const offline = network.isConnected === false || network.isInternetReachable === false;
  if (!offline) return null;
  return (
    <View accessibilityRole="alert" accessibilityLiveRegion="polite" style={[styles.bar, { backgroundColor: colors.warning }]}>
      <Text style={[styles.text, { color: colors.bg }]}>You are offline. Showing the last loaded data.</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { paddingVertical: 6, paddingHorizontal: 16 },
  text: { fontSize: 13, fontWeight: '600', textAlign: 'center' },
});
