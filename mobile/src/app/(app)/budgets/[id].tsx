import { useLocalSearchParams } from 'expo-router';
import { Linking } from 'react-native';

import { budgetsApi } from '../../../api/endpoints';
import type { Money } from '../../../api/types';
import { BulletList } from '../../../components/BulletList';
import { LocalEstimate, RatesAttribution } from '../../../components/LocalEstimate';
import { Card, ErrorBanner, Eyebrow, ListItem, Loading, Pill, Row, Screen, Section, Title, Txt } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';
import { codeLabel } from '../../../utils/format';

const amount = (value: Money | null) => (value ? `${value.display} ${value.currency}` : 'Unknown');

export default function BudgetDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data, error, loading, refresh, refreshing } = useResource(() => budgetsApi.budget(String(id)), [id]);
  const budget = data?.budget;
  return (
    <Screen onRefresh={refresh} refreshing={refreshing}>
      <ErrorBanner error={error} onRetry={refresh} />
      {loading ? <Loading /> : null}
      {budget ? (
        <>
          <Eyebrow>{`Budget estimate · version ${budget.version}`}</Eyebrow>
          <Title>{budget.title}</Title>
          <Pill label={`${codeLabel(budget.confidence)} confidence`} tone={budget.confidence === 'INSUFFICIENT' ? 'warning' : 'accent'} />
          {budget.scope_summary ? <Txt tone="muted">{budget.scope_summary}</Txt> : null}
          <Card>
            <Row label="Low" value={amount(budget.low)} />
            <LocalEstimate amount={budget.low} />
            <Row label="Typical" value={amount(budget.typical)} />
            <LocalEstimate amount={budget.typical} />
            <Row label="High" value={amount(budget.high)} />
            <LocalEstimate amount={budget.high} />
          </Card>
          <BulletList title="Line items" items={budget.line_items} empty="No evidence-backed line items yet." />
          <BulletList title="Assumptions" items={budget.assumptions} />
          <BulletList title="Exclusions" items={budget.exclusions} />
          {budget.sources && budget.sources.length > 0 ? (
            <Section title="Sources">
              {budget.sources.map((source) => (
                <ListItem key={source.url} title={source.title} subtitle={source.url} onPress={() => Linking.openURL(source.url)} />
              ))}
            </Section>
          ) : null}
          <RatesAttribution />
        </>
      ) : null}
    </Screen>
  );
}
