import { Stack, type ErrorBoundaryProps } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { KeyboardProvider } from 'react-native-keyboard-controller';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { UpdateGate } from '../components/UpdateGate';
import { Button, Screen, Title, Txt } from '../components/ui';
import { AuthProvider, useAuth } from '../auth/AuthProvider';
import { AppThemeProvider, useAppTheme } from '../theme/ThemeProvider';

SplashScreen.preventAutoHideAsync().catch(() => {
  // Already hidden (for example after a fast refresh). Nothing to do.
});

/** Last-resort screen for render crashes. No error details are shown or sent anywhere. */
export function ErrorBoundary({ retry }: ErrorBoundaryProps) {
  return (
    <KeyboardProvider statusBarTranslucent navigationBarTranslucent>
      <AppThemeProvider>
        <Screen scroll={false} edges={['top', 'bottom', 'left', 'right']}>
          <Title>Something went wrong</Title>
          <Txt tone="muted">Finova hit an unexpected problem on this screen. Your money and data are safe.</Txt>
          <Button label="Try again" onPress={retry} />
        </Screen>
      </AppThemeProvider>
    </KeyboardProvider>
  );
}

function RootNavigator() {
  const { status } = useAuth();
  const { scheme, colors } = useAppTheme();

  useEffect(() => {
    if (status !== 'loading') SplashScreen.hideAsync().catch(() => undefined);
  }, [status]);

  if (status === 'loading') return null;
  return (
    <>
      <StatusBar style={scheme === 'dark' ? 'light' : 'dark'} />
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.bg } }}>
        <Stack.Screen name="index" />
        <Stack.Protected guard={status === 'signedIn'}>
          <Stack.Screen name="(app)" />
        </Stack.Protected>
        <Stack.Protected guard={status === 'signedOut'}>
          <Stack.Screen name="(auth)" />
        </Stack.Protected>
      </Stack>
    </>
  );
}

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      {/* Measures the keyboard correctly on edge-to-edge Android, where the stock component under-pads. */}
      {/* Expo apps draw edge to edge, so both system bars are translucent. */}
      <KeyboardProvider statusBarTranslucent navigationBarTranslucent>
        <AppThemeProvider>
          <UpdateGate>
            <AuthProvider>
              <RootNavigator />
            </AuthProvider>
          </UpdateGate>
        </AppThemeProvider>
      </KeyboardProvider>
    </SafeAreaProvider>
  );
}
