import { Stack } from 'expo-router';

import { useAppTheme } from '../../theme/ThemeProvider';

export default function AppLayout() {
  const { colors } = useAppTheme();
  return (
    <Stack
      screenOptions={{
        headerStyle: { backgroundColor: colors.bg },
        headerTintColor: colors.text,
        headerShadowVisible: false,
        headerBackButtonDisplayMode: 'minimal',
        contentStyle: { backgroundColor: colors.bg },
      }}
    >
      <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
      <Stack.Screen name="transfer/new" options={{ title: 'Send to a Finova user' }} />
      <Stack.Screen name="transfer/[id]" options={{ title: 'Transfer' }} />
      <Stack.Screen name="transfers" options={{ title: 'Transfers' }} />
      <Stack.Screen name="ledger" options={{ title: 'Ledger history' }} />
      <Stack.Screen name="request/new" options={{ title: 'Request money' }} />
      <Stack.Screen name="request/[id]" options={{ title: 'Money request' }} />
      <Stack.Screen name="receive" options={{ title: 'Receive USDT' }} />
      <Stack.Screen name="send-usdt" options={{ title: 'Send USDT on-chain' }} />
      <Stack.Screen name="withdrawal/[id]" options={{ title: 'Withdrawal' }} />
      <Stack.Screen name="kyc" options={{ title: 'Identity verification' }} />
      <Stack.Screen name="edit-profile" options={{ title: 'Profile settings' }} />
      <Stack.Screen name="sessions" options={{ title: 'Signed-in devices' }} />
      <Stack.Screen name="delete-account" options={{ title: 'Delete account' }} />
      <Stack.Screen name="chat/new" options={{ title: 'New chat' }} />
      <Stack.Screen name="chat/[id]" options={{ title: 'Chat' }} />
      <Stack.Screen name="budgets/index" options={{ title: 'Budgets' }} />
      <Stack.Screen name="budgets/[id]" options={{ title: 'Budget estimate' }} />
      <Stack.Screen name="plans/index" options={{ title: 'Plans' }} />
      <Stack.Screen name="plans/[id]" options={{ title: 'Project plan' }} />
      <Stack.Screen name="tasks/index" options={{ title: 'Tasks' }} />
      <Stack.Screen name="tasks/new" options={{ title: 'New task' }} />
      <Stack.Screen name="tasks/[id]" options={{ title: 'Task' }} />
      <Stack.Screen name="shop/index" options={{ title: 'Shopping' }} />
      <Stack.Screen name="shop/proposals" options={{ title: 'My proposals' }} />
      <Stack.Screen name="shop/proposal/[id]" options={{ title: 'Proposal' }} />
      <Stack.Screen name="apps/index" options={{ title: 'Connected apps' }} />
      <Stack.Screen name="apps/[slug]" options={{ title: 'App' }} />
    </Stack>
  );
}
