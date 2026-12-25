import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Alert, FlatList, Linking, Pressable, ScrollView, StyleSheet, TextInput, View } from 'react-native';

import { ApiError } from '../../../api/client';
import { assistantApi } from '../../../api/endpoints';
import type { ChatMessage, ConversationDetail } from '../../../api/types';
import { TextPrompt } from '../../../components/TextPrompt';
import { Banner, Button, ErrorBanner, Loading, Screen, Txt } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';
import { useAppTheme } from '../../../theme/ThemeProvider';
import { radius, space, tap } from '../../../theme/tokens';
import { codeLabel, formatDateTime } from '../../../utils/format';
import { DICTATION_HINT } from '../../../utils/copy';

const MODE_LABEL: Record<string, string> = {
  connected: 'Connected AI · Review suggestions before acting',
  unavailable: 'AI connection unavailable · Guided reply',
  guided: 'Guided assistant',
};

function Bubble({ message, onLongPress }: { message: ChatMessage; onLongPress: () => void }) {
  const { colors } = useAppTheme();
  const mine = message.role === 'USER';
  return (
    <Pressable
      onLongPress={message.deleted || message.role === 'SYSTEM' ? undefined : onLongPress}
      accessibilityRole="text"
      accessibilityLabel={`${mine ? 'You' : 'Assistant'}: ${message.deleted ? 'Message deleted' : message.content}`}
      accessibilityHint={message.deleted ? undefined : 'Long press to delete'}
      style={[
        styles.bubble,
        mine ? styles.mine : styles.theirs,
        { backgroundColor: mine ? colors.accent : colors.surface, borderColor: colors.border },
      ]}
    >
      {message.deleted ? (
        <Txt tone="muted" style={styles.deleted}>Message deleted</Txt>
      ) : (
        <Txt selectable style={{ color: mine ? colors.buttonText : colors.text }}>{message.content}</Txt>
      )}
      {!mine && message.mode && !message.deleted ? (
        <Txt tone={message.mode === 'unavailable' ? 'warning' : 'muted'} style={styles.meta}>{MODE_LABEL[message.mode] ?? ''}</Txt>
      ) : null}
      {!mine && message.proposed_action && !message.deleted ? (
        <Txt tone="accent" style={styles.meta}>Proposed: {codeLabel(message.proposed_action)}</Txt>
      ) : null}
    </Pressable>
  );
}

export default function Chat() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const chatId = String(id);
  const { colors } = useAppTheme();
  const resource = useResource(() => assistantApi.get(chatId), [chatId]);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState<{ tone: 'success' | 'danger' | 'info'; text: string } | null>(null);
  const [renaming, setRenaming] = useState(false);
  const [renameError, setRenameError] = useState<string | undefined>();
  const [busy, setBusy] = useState<string | null>(null);
  const [showSources, setShowSources] = useState(false);
  const list = useRef<FlatList<ChatMessage>>(null);
  const data = resource.data;
  const { refresh, reload } = resource;

  // While research runs, poll quietly so new sources and replies appear.
  const waiting = data?.conversation.status === 'WAITING';
  useEffect(() => {
    if (!waiting) return undefined;
    const timer = setInterval(() => reload(), 5000);
    return () => clearInterval(timer);
  }, [waiting, reload]);

  const apply = (next: ConversationDetail) => resource.setData(next);

  const fail = (err: unknown, fallback: string) => setNotice({ tone: 'danger', text: err instanceof ApiError ? err.message : fallback });

  const send = async () => {
    const content = draft.trim();
    if (!content) return;
    setSending(true);
    setNotice(null);
    try {
      apply(await assistantApi.send(chatId, content));
      setDraft('');
    } catch (err) {
      fail(err, 'Message not sent. Try again.');
    } finally {
      setSending(false);
    }
  };

  const run = async (key: string, action: () => Promise<void>) => {
    setBusy(key);
    setNotice(null);
    try {
      await action();
    } catch (err) {
      fail(err, 'That did not work. Try again.');
    } finally {
      setBusy(null);
    }
  };

  const toggleStar = () =>
    run('star', async () => {
      apply(await assistantApi.update(chatId, { starred: !data?.conversation.starred }));
    });

  const rename = async (title: string) => {
    setRenameError(undefined);
    try {
      apply(await assistantApi.update(chatId, { title }));
      setRenaming(false);
    } catch (err) {
      setRenameError(err instanceof ApiError ? (err.fieldError('title') ?? err.message) : 'Could not rename.');
      throw err;
    }
  };

  const research = () =>
    run('research', async () => {
      const result = await assistantApi.research(chatId);
      setNotice({ tone: 'info', text: result.detail });
      refresh();
    });

  const saveBudget = () =>
    run('budget', async () => {
      const { budget } = await assistantApi.saveBudget(chatId);
      router.push({ pathname: '/budgets/[id]', params: { id: budget.id } });
    });

  const savePlan = () =>
    run('plan', async () => {
      const { plan } = await assistantApi.savePlan(chatId);
      router.push({ pathname: '/plans/[id]', params: { id: plan.id } });
    });

  const confirmDeleteChat = () =>
    Alert.alert('Delete this chat?', 'Its messages are removed. This cannot be undone.', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Delete',
        style: 'destructive',
        onPress: () =>
          run('delete', async () => {
            await assistantApi.remove(chatId);
            router.back();
          }),
      },
    ]);

  const confirmDeleteMessage = (message: ChatMessage) =>
    Alert.alert('Delete this message?', 'It is replaced with "Message deleted".', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Delete', style: 'destructive', onPress: () => run('message', async () => apply(await assistantApi.deleteMessage(chatId, message.id))) },
    ]);

  const fetchSource = (sourceId: string) =>
    run(`source-${sourceId}`, async () => {
      await assistantApi.fetchSource(sourceId);
      setNotice({ tone: 'info', text: 'Fetching evidence. Pull to refresh shortly.' });
    });

  const header = data ? (
    <View style={styles.header}>
      <Txt tone="muted" style={styles.small}>AI suggestions are informational until deterministic checks and your confirmation authorize an action.</Txt>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.actions}>
        <Button variant="secondary" label={data.conversation.starred ? 'Unstar' : 'Star'} onPress={toggleStar} loading={busy === 'star'} />
        <Button variant="secondary" label="Rename" onPress={() => setRenaming(true)} />
        <Button variant="secondary" label="Research" onPress={research} loading={busy === 'research'} />
        <Button variant="secondary" label="Save budget" onPress={saveBudget} loading={busy === 'budget'} />
        <Button variant="secondary" label="Save plan" onPress={savePlan} loading={busy === 'plan'} />
        <Button variant="danger" label="Delete chat" onPress={confirmDeleteChat} loading={busy === 'delete'} />
      </ScrollView>
      {data.sources.length > 0 ? (
        <View style={styles.sources}>
          <Button variant="secondary" label={`${showSources ? 'Hide' : 'Show'} sources (${data.sources.length})`} onPress={() => setShowSources((value) => !value)} />
          {showSources
            ? data.sources.map((source) => (
                <View key={source.id} style={[styles.source, { borderColor: colors.border, backgroundColor: colors.surface }]}>
                  <Pressable accessibilityRole="link" onPress={() => Linking.openURL(source.url)}>
                    <Txt tone="accent" style={styles.sourceTitle}>{source.title}</Txt>
                  </Pressable>
                  {source.snippet ? <Txt style={styles.small}>{source.snippet}</Txt> : null}
                  {source.evidence ? <Txt tone="muted" style={styles.small}>{source.evidence}</Txt> : null}
                  <Txt tone="muted" style={styles.small}>Observed {formatDateTime(source.observed_at)} · {codeLabel(source.status)}</Txt>
                  {source.status === 'DISCOVERED' ? (
                    <Button variant="secondary" label="Fetch evidence" onPress={() => fetchSource(source.id)} loading={busy === `source-${source.id}`} />
                  ) : null}
                </View>
              ))
            : null}
        </View>
      ) : null}
    </View>
  ) : undefined;

  return (
    <Screen scroll={false} edges={['left', 'right', 'bottom']}>
      <Stack.Screen options={{ title: data?.conversation.title ?? 'Chat' }} />
      <ErrorBanner error={resource.error} onRetry={refresh} />
      {notice ? <Banner tone={notice.tone} message={notice.text} /> : null}
      {resource.loading ? <Loading label="Loading chat" /> : null}
      <FlatList
        ref={list}
        style={styles.fill}
        data={data?.messages ?? []}
        keyExtractor={(item) => String(item.id)}
        ListHeaderComponent={header}
        renderItem={({ item }) => <Bubble message={item} onLongPress={() => confirmDeleteMessage(item)} />}
        onContentSizeChange={() => list.current?.scrollToEnd({ animated: false })}
        refreshing={resource.refreshing}
        onRefresh={refresh}
        ListFooterComponent={waiting ? <Txt tone="muted" style={styles.small} accessibilityLiveRegion="polite">Assistant is researching...</Txt> : undefined}
        contentContainerStyle={styles.messages}
      />
      <View style={[styles.composer, { borderTopColor: colors.border }]}>
        <TextInput
          value={draft}
          onChangeText={setDraft}
          placeholder="Message the assistant"
          placeholderTextColor={colors.muted}
          multiline
          maxLength={4000}
          accessibilityLabel="Message"
          accessibilityHint={DICTATION_HINT}
          style={[styles.input, { color: colors.text, backgroundColor: colors.surface, borderColor: colors.borderStrong }]}
        />
        <View style={styles.sendButton}>
          <Button label="Send" onPress={send} loading={sending} disabled={!draft.trim()} />
        </View>
      </View>
      <Txt tone="muted" style={styles.hint}>{DICTATION_HINT}</Txt>
      <TextPrompt
        visible={renaming}
        title="Rename chat"
        label="Chat name"
        initialValue={data?.conversation.title ?? ''}
        maxLength={160}
        confirmLabel="Save"
        error={renameError}
        onSubmit={rename}
        onCancel={() => {
          setRenaming(false);
          setRenameError(undefined);
        }}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  header: { gap: space.sm, paddingBottom: space.sm },
  actions: { gap: space.sm, paddingVertical: space.xs },
  sources: { gap: space.sm },
  source: { borderWidth: StyleSheet.hairlineWidth, borderRadius: radius.control, padding: space.md, gap: space.xs },
  sourceTitle: { fontWeight: '600' },
  messages: { gap: space.sm, paddingBottom: space.md },
  bubble: { maxWidth: '88%', borderRadius: radius.panel, padding: space.md, gap: space.xs, borderWidth: StyleSheet.hairlineWidth },
  mine: { alignSelf: 'flex-end' },
  theirs: { alignSelf: 'flex-start' },
  deleted: { fontStyle: 'italic' },
  meta: { fontSize: 12, lineHeight: 16 },
  small: { fontSize: 13, lineHeight: 18 },
  composer: { flexDirection: 'row', alignItems: 'flex-end', gap: space.sm, paddingTop: space.sm, borderTopWidth: StyleSheet.hairlineWidth },
  input: { flex: 1, minHeight: tap, maxHeight: 140, borderWidth: 1, borderRadius: radius.control, paddingHorizontal: space.md, paddingVertical: 10, fontSize: 16 },
  sendButton: { width: 88 },
  hint: { fontSize: 12, textAlign: 'center' },
});
