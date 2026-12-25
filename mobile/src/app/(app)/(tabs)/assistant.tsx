import { router, type Href } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { assistantApi } from '../../../api/endpoints';
import type { Conversation } from '../../../api/types';
import { useAuth } from '../../../auth/AuthProvider';
import { AccountNotices } from '../../../components/AccountNotices';
import { Button, Empty, ErrorBanner, ListItem, Loading, Pill, Screen, Section, Txt } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';
import { codeLabel, formatDateTime } from '../../../utils/format';

const SECTIONS: { label: string; href: Href }[] = [
  { label: 'Budgets', href: '/budgets' },
  { label: 'Plans', href: '/plans' },
  { label: 'Tasks', href: '/tasks' },
  { label: 'Shopping', href: '/shop' },
  { label: 'Apps', href: '/apps' },
];

function ChatRow({ item }: { item: Conversation }) {
  return (
    <ListItem
      title={item.title}
      subtitle={`${codeLabel(item.intent)} · ${formatDateTime(item.updated_at)}`}
      onPress={() => router.push({ pathname: '/chat/[id]', params: { id: item.id } })}
      trailing={item.status === 'WAITING' ? <Pill label="Researching" tone="warning" /> : undefined}
    />
  );
}

export default function AssistantHome() {
  const { user } = useAuth();
  const starred = useResource(() => assistantApi.conversations('1'));
  const recent = useResource(() => assistantApi.conversations('0'));
  const refresh = () => {
    starred.refresh();
    recent.refresh();
  };

  return (
    <Screen onRefresh={refresh} refreshing={recent.refreshing}>
      <AccountNotices user={user} />
      <Txt tone="muted">Ask for help buying, budgeting or planning. Suggestions are informational until you review and confirm an action.</Txt>
      <Button label="New chat" onPress={() => router.push('/chat/new')} />
      <View style={styles.sections} accessibilityRole="menu">
        {SECTIONS.map((section) => (
          <View key={section.label} style={styles.section}>
            <Button variant="secondary" label={section.label} onPress={() => router.push(section.href)} />
          </View>
        ))}
      </View>
      <ErrorBanner error={recent.error ?? starred.error} onRetry={refresh} />
      {recent.loading ? <Loading label="Loading chats" /> : null}
      {starred.data && starred.data.results.length > 0 ? (
        <Section title="Starred">
          {starred.data.results.map((item) => <ChatRow key={item.id} item={item} />)}
        </Section>
      ) : null}
      <Section title="Recent chats">
        {recent.data && recent.data.results.length === 0 ? <Empty title="No chats yet" message="Start a chat to get guided help." /> : null}
        {recent.data?.results.map((item) => <ChatRow key={item.id} item={item} />)}
      </Section>
    </Screen>
  );
}

const styles = StyleSheet.create({
  sections: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  section: { flexBasis: '30%', flexGrow: 1 },
});
