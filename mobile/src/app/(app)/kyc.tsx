import { useState } from 'react';
import { Image, StyleSheet, Switch, View } from 'react-native';

import { ApiError } from '../../api/client';
import { accountApi } from '../../api/endpoints';
import { useAuth } from '../../auth/AuthProvider';
import { PhotoCapture, type CapturedFile } from '../../components/CameraCapture';
import { FaceVideoCapture } from '../../components/FaceVideoCapture';
import { Banner, Button, Card, ErrorBanner, Field, Loading, Row, Screen, Section, Txt } from '../../components/ui';
import { useResource } from '../../hooks/useResource';
import { useAppTheme } from '../../theme/ThemeProvider';
import { formatDateTime } from '../../utils/format';
import { buildKycForm } from '../../utils/kyc';

const STATUS = { NOT_SUBMITTED: 'Not submitted', PENDING: 'Pending review', APPROVED: 'Approved', REJECTED: 'Needs changes' } as const;
const TWO_SIDED = new Set(['NATIONAL_ID', 'DRIVING_LICENCE']);

type Shot = 'document_front' | 'document_back' | 'face_still';
const SHOTS: Record<Shot, { title: string; hint: string; facing: 'front' | 'back'; file: string }> = {
  document_front: {
    title: 'Document front',
    hint: 'Passport photo page, or the front of your NID or licence. Fill the frame and avoid glare.',
    facing: 'back',
    file: 'document-front.jpg',
  },
  document_back: { title: 'Document back', hint: 'The back of your NID card or driving licence.', facing: 'back', file: 'document-back.jpg' },
  face_still: { title: 'Face photo', hint: 'Look straight at the camera in good light. Remove sunglasses or a hat.', facing: 'front', file: 'face-photo.jpg' },
};

export default function Kyc() {
  const { refreshUser } = useAuth();
  const { colors } = useAppTheme();
  const resource = useResource(() => accountApi.kyc());
  const [form, setForm] = useState({ legal_name: '', date_of_birth: '', country_code: '', document_type: '', document_number: '' });
  const [consent, setConsent] = useState(false);
  const [files, setFiles] = useState<Partial<Record<Shot | 'face_video', CapturedFile>>>({});
  const [shot, setShot] = useState<Shot | null>(null);
  const [recording, setRecording] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof typeof form) => (value: string) => setForm((current) => ({ ...current, [key]: value }));
  const needsBack = TWO_SIDED.has(form.document_type);

  const missing = [
    !files.document_front && 'the document front',
    needsBack && !files.document_back && 'the document back',
    !files.face_still && 'your face photo',
    !files.face_video && 'the face video',
  ].filter(Boolean) as string[];

  const submit = async () => {
    if (missing.length) {
      setError(new ApiError(400, 'validation_error', `Capture ${missing.join(', ')} first.`));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const upload = { ...files };
      if (!needsBack) delete upload.document_back;
      const body = buildKycForm({ ...form, country_code: form.country_code.trim().toUpperCase() }, consent, upload);
      const result = await accountApi.submitKyc(body);
      resource.setData({ kyc: result.kyc, document_types: resource.data?.document_types ?? [] });
      setFiles({});
      setForm((current) => ({ ...current, document_number: '' }));
      refreshUser().catch(() => undefined);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, 'unknown', 'Could not submit.'));
    } finally {
      setBusy(false);
    }
  };

  const fieldError = (name: string) => error?.fieldError(name);
  const data = resource.data;

  const thumb = (key: Shot) => {
    const file = files[key];
    return (
      <View style={styles.capture} key={key}>
        <Txt style={styles.label}>{SHOTS[key].title}</Txt>
        {file ? <Image source={{ uri: file.uri }} style={styles.thumb} accessibilityLabel={`${SHOTS[key].title} preview`} /> : null}
        <Button variant={file ? 'secondary' : 'primary'} label={file ? 'Retake' : `Take ${SHOTS[key].title.toLowerCase()}`} onPress={() => setShot(key)} />
        {fieldError(key) ? <Txt tone="danger">{fieldError(key)}</Txt> : null}
      </View>
    );
  };

  return (
    <Screen onRefresh={resource.refresh} refreshing={resource.refreshing}>
      <ErrorBanner error={resource.error} onRetry={resource.refresh} />
      {resource.loading ? <Loading /> : null}
      {data ? (
        <>
          <Card>
            <Row label="Status" value={STATUS[data.kyc.status]} />
            {data.kyc.document_last4 ? <Row label="Document" value={`${data.kyc.document_type} ending ${data.kyc.document_last4}`} /> : null}
            {data.kyc.submitted_at ? <Row label="Submitted" value={formatDateTime(data.kyc.submitted_at)} /> : null}
            {data.kyc.rejection_reason ? <Row label="What to fix" value={data.kyc.rejection_reason} /> : null}
          </Card>
          {data.kyc.can_submit ? (
            <>
              <Txt tone="muted">
                An administrator reviews your details, document photos and a short face video. Everything is encrypted, every view is logged, and the photos and video are deleted 30 days after the decision.
              </Txt>
              {error && Object.keys(error.fields).length === 0 ? <Banner tone="danger" message={error.message} /> : null}

              <Section title="1. Your details">
                <Field label="Full legal name" value={form.legal_name} onChangeText={set('legal_name')} autoComplete="name" error={fieldError('legal_name')} />
                <Field label="Date of birth" value={form.date_of_birth} onChangeText={set('date_of_birth')} placeholder="YYYY-MM-DD" keyboardType="numbers-and-punctuation" error={fieldError('date_of_birth')} />
                <Field label="Country code" value={form.country_code} onChangeText={set('country_code')} autoCapitalize="characters" maxLength={2} hint="Two letters, for example BD or US." error={fieldError('country_code')} />
                <Txt style={styles.label}>Document type</Txt>
                <View style={styles.options}>
                  {data.document_types.map((option) => (
                    <Button key={option.value} label={option.label} variant={form.document_type === option.value ? 'primary' : 'secondary'} onPress={() => set('document_type')(option.value)} />
                  ))}
                </View>
                {fieldError('document_type') ? <Txt tone="danger">{fieldError('document_type')}</Txt> : null}
                <Field label="Document number" value={form.document_number} onChangeText={set('document_number')} secureTextEntry autoCapitalize="characters" autoCorrect={false} error={fieldError('document_number')} />
              </Section>

              <Section title="2. Document photos">
                {thumb('document_front')}
                {needsBack ? thumb('document_back') : null}
              </Section>

              <Section title="3. Face">
                {thumb('face_still')}
                <View style={styles.capture}>
                  <Txt style={styles.label}>Face video</Txt>
                  <Txt tone="muted">9 seconds, no sound: look straight, turn left, then turn right.</Txt>
                  {files.face_video ? <Txt tone="accent">Video recorded.</Txt> : null}
                  <Button variant={files.face_video ? 'secondary' : 'primary'} label={files.face_video ? 'Record again' : 'Record face video'} onPress={() => setRecording(true)} />
                  {fieldError('face_video') ? <Txt tone="danger">{fieldError('face_video')}</Txt> : null}
                </View>
              </Section>

              <View style={styles.consent}>
                <Switch value={consent} onValueChange={setConsent} trackColor={{ true: colors.accent }} accessibilityLabel="Consent to identity review" />
                <Txt style={styles.flex}>I confirm these identity details are accurate and may be reviewed for account verification.</Txt>
              </View>
              {fieldError('consent') ? <Txt tone="danger">{fieldError('consent')}</Txt> : null}
              <Button label={busy ? 'Uploading...' : 'Submit for review'} onPress={submit} loading={busy} />

              <PhotoCapture
                visible={shot !== null}
                facing={shot ? SHOTS[shot].facing : 'back'}
                title={shot ? SHOTS[shot].title : ''}
                hint={shot ? SHOTS[shot].hint : ''}
                fileName={shot ? SHOTS[shot].file : 'photo.jpg'}
                onCaptured={(file) => {
                  if (shot) setFiles((current) => ({ ...current, [shot]: file }));
                  setShot(null);
                }}
                onClose={() => setShot(null)}
              />
              <FaceVideoCapture
                visible={recording}
                onCaptured={(file) => {
                  setFiles((current) => ({ ...current, face_video: file }));
                  setRecording(false);
                }}
                onClose={() => setRecording(false)}
              />
            </>
          ) : null}
        </>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  label: { fontWeight: '600' },
  options: { gap: 8 },
  capture: { gap: 8, paddingVertical: 4 },
  thumb: { width: '100%', aspectRatio: 4 / 3, borderRadius: 10, backgroundColor: '#000' },
  consent: { flexDirection: 'row', gap: 12, alignItems: 'center' },
  flex: { flex: 1 },
});
