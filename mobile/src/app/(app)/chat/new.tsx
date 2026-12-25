import { router } from 'expo-router';
import { useState } from 'react';
import { StyleSheet } from 'react-native';

import { ApiError } from '../../../api/client';
import { assistantApi } from '../../../api/endpoints';
import { Banner, Button, Field, Screen, Txt } from '../../../components/ui';
import { DICTATION_HINT } from '../../../utils/copy';

export default function NewChat() {
  const [content, setContent] = useState('');
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await assistantApi.start(content.trim());
      router.replace({ pathname: '/chat/[id]', params: { id: result.conversation.id } });
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, 'unknown', 'Could not start the chat.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      <Txt tone="muted">Describe what you need, want to compare, or want to budget.</Txt>
      {error && Object.keys(error.fields).length === 0 ? <Banner tone="danger" message={error.message} /> : null}
      <Field
        label="What would you like help with?"
        value={content}
        onChangeText={setContent}
        multiline
        maxLength={4000}
        placeholder="For example: a budget for a small online shop"
        hint={DICTATION_HINT}
        error={error?.fieldError('content')}
        style={styles.input}
        autoFocus
      />
      <Button label="Start chat" onPress={send} loading={busy} disabled={!content.trim()} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  input: { minHeight: 120, paddingTop: 10, textAlignVertical: 'top' },
});
