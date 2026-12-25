import { useLocalSearchParams } from 'expo-router';

import { budgetsApi } from '../../../api/endpoints';
import { BulletList } from '../../../components/BulletList';
import { ErrorBanner, Eyebrow, Loading, Screen, Title, Txt } from '../../../components/ui';
import { useResource } from '../../../hooks/useResource';

export default function PlanDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data, error, loading, refresh, refreshing } = useResource(() => budgetsApi.plan(String(id)), [id]);
  const plan = data?.plan;
  return (
    <Screen onRefresh={refresh} refreshing={refreshing}>
      <ErrorBanner error={error} onRetry={refresh} />
      {loading ? <Loading /> : null}
      {plan ? (
        <>
          <Eyebrow>Project plan</Eyebrow>
          <Title>{plan.title}</Title>
          {plan.summary ? <Txt tone="muted">{plan.summary}</Txt> : null}
          <BulletList title="Requirements" items={plan.requirements} />
          <BulletList title="Deliverables" items={plan.deliverables} />
          <BulletList title="Dependencies" items={plan.dependencies} />
          <BulletList title="Risks" items={plan.risks} />
          <BulletList title="Next actions" items={plan.next_actions} />
        </>
      ) : null}
    </Screen>
  );
}
