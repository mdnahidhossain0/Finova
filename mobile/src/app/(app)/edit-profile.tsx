import { router } from 'expo-router';
import { useState } from 'react';
import { StyleSheet } from 'react-native';

import { ApiError } from '../../api/client';
import { accountApi, authApi } from '../../api/endpoints';
import { useAuth } from '../../auth/AuthProvider';
import { CountryPicker } from '../../components/CountryPicker';
import { Banner, Button, Field, ListItem, Screen, Txt } from '../../components/ui';
import { useResource } from '../../hooks/useResource';

export default function EditProfile() {
  const { user, setUser } = useAuth();
  const countries = useResource(() => authApi.countries());
  const [name, setName] = useState(user?.name ?? '');
  const [country, setCountry] = useState(user?.country ?? '');
  const [timezone, setTimezone] = useState(user?.timezone ?? 'UTC');
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const selected = countries.data?.results.find((item) => item.code === country);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await accountApi.updateProfile({ name: name.trim(), country, timezone: timezone.trim() });
      setUser(result.user);
      router.back();
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, 'unknown', 'Could not save.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      {error && Object.keys(error.fields).length === 0 ? <Banner tone="danger" message={error.message} /> : null}
      <Field label="Name" value={name} onChangeText={setName} autoComplete="name" maxLength={80} error={error?.fieldError('display_name')} />
      <Txt style={styles.label}>Country</Txt>
      <ListItem
        title={selected ? selected.name : country || 'Not set'}
        subtitle={selected ? `Local estimates in ${selected.currency}` : 'Choose your country to see local-currency estimates'}
        onPress={() => setPicking(true)}
        accessibilityLabel={`Country: ${selected?.name ?? 'not set'}. Change country`}
      />
      {error?.fieldError('country') ? <Txt tone="danger">{error.fieldError('country')}</Txt> : null}
      <Txt tone="muted" style={styles.small}>Balances and payments stay in USD. Your country only adds an approximate local amount next to them.</Txt>
      <Field
        label="Timezone"
        value={timezone}
        onChangeText={setTimezone}
        autoCapitalize="none"
        autoCorrect={false}
        hint="For example Asia/Dhaka or UTC."
        error={error?.fieldError('timezone')}
      />
      <Button label="Save" onPress={save} loading={busy} />
      <CountryPicker
        visible={picking}
        countries={countries.data?.results ?? []}
        selected={country}
        onSelect={(code) => {
          setCountry(code);
          setPicking(false);
        }}
        onClose={() => setPicking(false)}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  label: { fontWeight: '600' },
  small: { fontSize: 13 },
});
