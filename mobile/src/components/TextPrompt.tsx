import { useState } from 'react';
import { KeyboardAvoidingView, Modal, StyleSheet, View } from 'react-native';

import { Button, Field, Title } from './ui';
import { useAppTheme } from '../theme/ThemeProvider';
import { radius, space } from '../theme/tokens';

type Props = {
  visible: boolean;
  title: string;
  label: string;
  initialValue?: string;
  confirmLabel: string;
  maxLength?: number;
  multiline?: boolean;
  error?: string;
  /** Throw to keep the sheet open (the caller shows the error). */
  onSubmit: (value: string) => Promise<void>;
  onCancel: () => void;
};

/** Bottom sheet with one text field, used for renaming chats, notes and dispute reasons. */
export function TextPrompt(props: Props) {
  return (
    <Modal visible={props.visible} transparent animationType="slide" onRequestClose={props.onCancel}>
      {/* Mounted only while open, so each opening starts from initialValue. */}
      {props.visible ? <PromptSheet {...props} /> : null}
    </Modal>
  );
}

function PromptSheet({ title, label, initialValue = '', confirmLabel, maxLength, multiline, error, onSubmit, onCancel }: Props) {
  const { colors } = useAppTheme();
  const [value, setValue] = useState(initialValue);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    try {
      await onSubmit(value);
    } catch {
      // The caller passes the error back through `error`.
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView behavior="padding" style={styles.backdrop}>
        <View style={[styles.sheet, { backgroundColor: colors.surface, borderColor: colors.border }]}>
          <Title style={styles.title}>{title}</Title>
          <Field
            label={label}
            value={value}
            onChangeText={setValue}
            maxLength={maxLength}
            multiline={multiline}
            error={error}
            autoFocus
            style={multiline ? styles.multiline : undefined}
          />
          <Button label={confirmLabel} onPress={submit} loading={busy} />
          <Button label="Cancel" variant="secondary" onPress={onCancel} disabled={busy} />
        </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(0,0,0,0.45)' },
  sheet: { padding: space.xl, gap: space.md, borderTopLeftRadius: radius.panel, borderTopRightRadius: radius.panel, borderWidth: StyleSheet.hairlineWidth },
  title: { fontSize: 22 },
  multiline: { minHeight: 96, paddingTop: space.sm, textAlignVertical: 'top' },
});
