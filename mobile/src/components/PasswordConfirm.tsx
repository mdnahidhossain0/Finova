import { useState } from 'react';
import { KeyboardAvoidingView, Modal, StyleSheet, View } from 'react-native';

import { Button, Field, Title, Txt } from './ui';
import { confirmWithBiometrics } from '../auth/biometrics';
import { useAppTheme } from '../theme/ThemeProvider';
import { radius, space } from '../theme/tokens';

type Props = {
  visible: boolean;
  title: string;
  summary: string;
  confirmLabel: string;
  /** Runs after biometrics pass (or are unavailable). Throw to keep the sheet open. */
  onConfirm: (password: string) => Promise<void>;
  onCancel: () => void;
  error?: string;
};

/**
 * The confirmation step for money movements: device biometrics where available, then the
 * account password, which the server checks again. Matches the web app's password re-entry.
 */
export function PasswordConfirm({ visible, title, summary, confirmLabel, onConfirm, onCancel, error }: Props) {
  const { colors } = useAppTheme();
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState<string | undefined>();

  const close = () => {
    setPassword('');
    setLocalError(undefined);
    onCancel();
  };

  const submit = async () => {
    if (!password) {
      setLocalError('Enter your password.');
      return;
    }
    setBusy(true);
    setLocalError(undefined);
    try {
      const biometric = await confirmWithBiometrics(title);
      if (biometric === 'failed') {
        setLocalError('Biometric check was cancelled or failed.');
        return;
      }
      await onConfirm(password);
      setPassword('');
    } catch {
      // The caller shows the server error through `error`.
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={close}>
      {/* Keeps the password field and buttons above the keyboard (edge-to-edge windows do not resize). */}
      <KeyboardAvoidingView behavior="padding" style={styles.backdrop}>
        <View style={[styles.sheet, { backgroundColor: colors.surface, borderColor: colors.border }]}>
          <Title style={styles.title}>{title}</Title>
          <Txt>{summary}</Txt>
          <Field
            label="Password"
            secureTextEntry
            autoComplete="current-password"
            textContentType="password"
            value={password}
            onChangeText={setPassword}
            error={localError ?? error}
            hint="Confirm with your current password."
            returnKeyType="done"
            onSubmitEditing={submit}
            autoFocus
          />
          <Button label={confirmLabel} onPress={submit} loading={busy} />
          <Button label="Cancel" variant="secondary" onPress={close} disabled={busy} />
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(0,0,0,0.45)' },
  sheet: { padding: space.xl, gap: space.md, borderTopLeftRadius: radius.panel, borderTopRightRadius: radius.panel, borderWidth: StyleSheet.hairlineWidth },
  title: { fontSize: 22 },
});
