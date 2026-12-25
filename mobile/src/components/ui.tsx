import { forwardRef, type ReactNode } from 'react';
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type TextInputInstance,
  type TextInputProps,
  type TextProps,
  type ViewStyle,
} from 'react-native';
import { KeyboardAvoidingView } from 'react-native-keyboard-controller';
import { SafeAreaView } from 'react-native-safe-area-context';

import { OfflineBanner } from './OfflineBanner';
import type { ApiError } from '../api/client';
import { useAppTheme } from '../theme/ThemeProvider';
import { radius, space, tap } from '../theme/tokens';

type ScreenProps = {
  children: ReactNode;
  refreshing?: boolean;
  onRefresh?: () => void;
  scroll?: boolean;
  edges?: ('top' | 'bottom' | 'left' | 'right')[];
};

export function Screen({ children, refreshing = false, onRefresh, scroll = true, edges = ['left', 'right'] }: ScreenProps) {
  const { colors } = useAppTheme();
  const body = scroll ? (
    <ScrollView
      contentContainerStyle={styles.content}
      keyboardShouldPersistTaps="handled"
      refreshControl={onRefresh ? <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.accent} colors={[colors.accent]} /> : undefined}
    >
      {children}
    </ScrollView>
  ) : (
    <View style={[styles.content, styles.fill]}>{children}</View>
  );
  return (
    <SafeAreaView edges={edges} style={[styles.fill, { backgroundColor: colors.bg }]}>
      <OfflineBanner />
      {/* automaticOffset accounts for the navigation header above the screen. */}
      <KeyboardAvoidingView behavior="padding" automaticOffset style={styles.fill}>
        {body}
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

type Tone = 'default' | 'muted' | 'accent' | 'danger' | 'warning';

export function Txt({ tone = 'default', style, ...props }: TextProps & { tone?: Tone }) {
  const { colors } = useAppTheme();
  const color = { default: colors.text, muted: colors.muted, accent: colors.accent, danger: colors.danger, warning: colors.warning }[tone];
  return <Text {...props} style={[styles.body, { color }, style]} />;
}

export function Title({ children, style }: { children: ReactNode; style?: TextProps['style'] }) {
  return (
    <Txt accessibilityRole="header" style={[styles.title, style]}>
      {children}
    </Txt>
  );
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return <Txt tone="accent" style={styles.eyebrow}>{children}</Txt>;
}

export function Card({ children, style }: { children: ReactNode; style?: ViewStyle }) {
  const { colors } = useAppTheme();
  return <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.border }, style]}>{children}</View>;
}

type ButtonProps = {
  label: string;
  onPress: () => void;
  variant?: 'primary' | 'secondary' | 'danger';
  loading?: boolean;
  disabled?: boolean;
  accessibilityHint?: string;
};

export function Button({ label, onPress, variant = 'primary', loading = false, disabled = false, accessibilityHint }: ButtonProps) {
  const { colors } = useAppTheme();
  const inactive = disabled || loading;
  const background = variant === 'primary' ? colors.accent : variant === 'danger' ? colors.danger : colors.surface;
  const text = variant === 'primary' ? colors.buttonText : variant === 'danger' ? colors.dangerText : colors.text;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: inactive, busy: loading }}
      disabled={inactive}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        { backgroundColor: background, borderColor: variant === 'secondary' ? colors.borderStrong : background, opacity: inactive ? 0.55 : pressed ? 0.85 : 1 },
      ]}
    >
      {loading ? <ActivityIndicator color={text} /> : <Text style={[styles.buttonText, { color: text }]}>{label}</Text>}
    </Pressable>
  );
}

type FieldProps = TextInputProps & { label: string; error?: string; hint?: string };

export const Field = forwardRef<TextInputInstance, FieldProps>(function Field({ label, error, hint, style, ...props }, ref) {
  const { colors } = useAppTheme();
  return (
    <View style={styles.field}>
      <Txt style={styles.label}>{label}</Txt>
      <TextInput
        ref={ref}
        accessibilityLabel={label}
        accessibilityHint={error ?? hint}
        placeholderTextColor={colors.muted}
        style={[
          styles.input,
          { color: colors.text, backgroundColor: colors.surface, borderColor: error ? colors.danger : colors.borderStrong },
          style,
        ]}
        {...props}
      />
      {error ? (
        <Txt tone="danger" style={styles.small} accessibilityLiveRegion="polite">
          {error}
        </Txt>
      ) : hint ? (
        <Txt tone="muted" style={styles.small}>
          {hint}
        </Txt>
      ) : null}
    </View>
  );
});

export function Banner({ tone = 'info', title, message, action }: { tone?: 'info' | 'warning' | 'danger' | 'success'; title?: string; message: string; action?: ReactNode }) {
  const { colors } = useAppTheme();
  const accent = { info: colors.accent, success: colors.accent, warning: colors.warning, danger: colors.danger }[tone];
  return (
    <View accessibilityRole="alert" style={[styles.banner, { borderColor: accent, backgroundColor: colors.surface2 }]}>
      {title ? <Txt style={[styles.bannerTitle, { color: accent }]}>{title}</Txt> : null}
      <Txt>{message}</Txt>
      {action}
    </View>
  );
}

export function ErrorBanner({ error, onRetry }: { error: ApiError | null; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <Banner
      tone="danger"
      message={error.message}
      action={onRetry ? <Button variant="secondary" label="Try again" onPress={onRetry} /> : undefined}
    />
  );
}

export function Loading({ label = 'Loading' }: { label?: string }) {
  const { colors } = useAppTheme();
  return (
    <View style={styles.loading} accessibilityLabel={label} accessibilityRole="progressbar">
      <ActivityIndicator color={colors.accent} size="large" />
    </View>
  );
}

export function Empty({ title, message }: { title: string; message?: string }) {
  return (
    <View style={styles.empty}>
      <Txt style={styles.emptyTitle}>{title}</Txt>
      {message ? <Txt tone="muted" style={styles.center}>{message}</Txt> : null}
    </View>
  );
}

export function Row({ label, value, mono = false }: { label: string; value: ReactNode; mono?: boolean }) {
  const { colors } = useAppTheme();
  return (
    <View style={[styles.row, { borderBottomColor: colors.border }]} accessible accessibilityLabel={typeof value === 'string' ? `${label}: ${value}` : undefined}>
      <Txt tone="muted" style={styles.rowLabel}>{label}</Txt>
      {typeof value === 'string' ? <Txt selectable style={[styles.rowValue, mono && styles.mono]}>{value}</Txt> : value}
    </View>
  );
}

export function Pill({ label, tone = 'muted' }: { label: string; tone?: 'muted' | 'accent' | 'warning' | 'danger' }) {
  const { colors } = useAppTheme();
  const color = { muted: colors.muted, accent: colors.accent, warning: colors.warning, danger: colors.danger }[tone];
  return (
    <View style={[styles.pill, { borderColor: color }]}>
      <Text style={[styles.pillText, { color }]}>{label}</Text>
    </View>
  );
}

export function statusTone(status: string): 'muted' | 'accent' | 'warning' | 'danger' {
  if (['POSTED', 'ACCEPTED', 'APPROVED', 'COMPLETED', 'CREDITED', 'SUCCESS', 'PASS'].includes(status)) return 'accent';
  if (['PENDING', 'SUBMITTED', 'REVIEW', 'WAITING'].includes(status)) return 'warning';
  if (['REJECTED', 'FAILED', 'BLOCKED', 'DECLINED', 'REVOKED'].includes(status)) return 'danger';
  return 'muted';
}

type ListItemProps = { title: string; subtitle?: string; trailing?: ReactNode; onPress?: () => void; accessibilityLabel?: string };

export function ListItem({ title, subtitle, trailing, onPress, accessibilityLabel }: ListItemProps) {
  const { colors } = useAppTheme();
  return (
    <Pressable
      disabled={!onPress}
      onPress={onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      accessibilityLabel={accessibilityLabel ?? [title, subtitle].filter(Boolean).join(', ')}
      style={({ pressed }) => [styles.listItem, { borderBottomColor: colors.border, opacity: pressed ? 0.7 : 1 }]}
    >
      <View style={styles.fill}>
        <Txt style={styles.listTitle} numberOfLines={1}>{title}</Txt>
        {subtitle ? <Txt tone="muted" style={styles.small} numberOfLines={2}>{subtitle}</Txt> : null}
      </View>
      {trailing}
    </Pressable>
  );
}

export function Section({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <View style={styles.section}>
      <View style={styles.sectionHeader}>
        <Txt accessibilityRole="header" style={styles.sectionTitle}>{title}</Txt>
        {action}
      </View>
      {children}
    </View>
  );
}

export const styles = StyleSheet.create({
  fill: { flex: 1 },
  content: { padding: space.lg, gap: space.lg, paddingBottom: space.xxl },
  body: { fontSize: 15, lineHeight: 22 },
  title: { fontSize: 26, lineHeight: 32, fontWeight: '700', letterSpacing: -0.3 },
  eyebrow: { fontSize: 12, fontWeight: '700', letterSpacing: 1, textTransform: 'uppercase' },
  card: { borderWidth: StyleSheet.hairlineWidth, borderRadius: radius.panel, padding: space.lg, gap: space.md },
  button: { minHeight: tap, borderRadius: radius.control, borderWidth: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: space.lg },
  buttonText: { fontSize: 16, fontWeight: '600' },
  field: { gap: space.xs },
  label: { fontSize: 14, fontWeight: '600' },
  input: { minHeight: tap, borderWidth: 1, borderRadius: radius.control, paddingHorizontal: space.md, fontSize: 16 },
  small: { fontSize: 13, lineHeight: 18 },
  banner: { borderLeftWidth: 4, borderRadius: radius.control, padding: space.md, gap: space.sm },
  bannerTitle: { fontWeight: '700' },
  loading: { paddingVertical: space.xxl, alignItems: 'center' },
  empty: { paddingVertical: space.xl, alignItems: 'center', gap: space.xs },
  emptyTitle: { fontWeight: '600', fontSize: 16 },
  center: { textAlign: 'center' },
  row: { paddingVertical: space.sm, borderBottomWidth: StyleSheet.hairlineWidth, gap: 2 },
  rowLabel: { fontSize: 13 },
  rowValue: { fontSize: 15, fontWeight: '500' },
  mono: { fontFamily: 'monospace', fontSize: 13 },
  pill: { borderWidth: 1, borderRadius: 999, paddingHorizontal: space.sm, paddingVertical: 2, alignSelf: 'flex-start' },
  pillText: { fontSize: 12, fontWeight: '600' },
  listItem: { flexDirection: 'row', alignItems: 'center', gap: space.md, minHeight: tap + 12, paddingVertical: space.sm, borderBottomWidth: StyleSheet.hairlineWidth },
  listTitle: { fontWeight: '600' },
  section: { gap: space.sm },
  sectionHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  sectionTitle: { fontSize: 18, fontWeight: '700' },
});
