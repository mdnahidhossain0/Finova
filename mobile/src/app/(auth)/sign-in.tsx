import { Link } from 'expo-router';
import { useRef, useState } from 'react';
import { Image, StyleSheet, View, type TextInputInstance } from 'react-native';

import { ApiError } from '../../api/client';
import { useAuth } from '../../auth/AuthProvider';
import { Banner, Button, Field, Screen, Title, Txt } from '../../components/ui';
import { isEmail } from '../../utils/format';

export default function SignIn() {
  const { signIn, notice } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const passwordRef = useRef<TextInputInstance>(null);

  const submit = async () => {
    if (!isEmail(email) || !password) {
      setError('Enter your email and password.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await signIn(email, password);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Sign-in failed. Try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen edges={['top', 'bottom', 'left', 'right']}>
      <View style={styles.brand}>
        <Image source={require('../../../assets/splash-icon.png')} style={styles.logo} resizeMode="contain" accessibilityLabel="Finova" />
        <Title>Sign in to Finova</Title>
        <Txt tone="muted">AI-Powered Autonomous Wallet</Txt>
      </View>
      {notice ? <Banner tone="warning" message={notice} /> : null}
      {error ? <Banner tone="danger" message={error} /> : null}
      <Field
        label="Email address"
        value={email}
        onChangeText={setEmail}
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="email"
        keyboardType="email-address"
        textContentType="username"
        returnKeyType="next"
        onSubmitEditing={() => passwordRef.current?.focus()}
      />
      <Field
        ref={passwordRef}
        label="Password"
        value={password}
        onChangeText={setPassword}
        secureTextEntry
        autoComplete="current-password"
        textContentType="password"
        returnKeyType="go"
        onSubmitEditing={submit}
      />
      <Button label="Sign in" onPress={submit} loading={busy} />
      <Link href="/forgot-password" style={styles.link}>
        <Txt tone="accent">Forgot your password?</Txt>
      </Link>
      <Link href="/register" style={styles.link}>
        <Txt tone="accent">New to Finova? Create an account</Txt>
      </Link>
    </Screen>
  );
}

const styles = StyleSheet.create({
  brand: { alignItems: 'center', gap: 6, marginTop: 24 },
  logo: { width: 140, height: 140, borderRadius: 28 },
  link: { alignSelf: 'center', paddingVertical: 10 },
});
