/**
 * Normalize a typed amount to the API's decimal string ("12.30"), or null when invalid.
 * Accepts at most two decimals and never goes through floating point.
 */
export function normalizeAmount(input: string): string | null {
  const text = input.trim().replace(/,/g, '');
  const match = /^(\d{1,12})(?:\.(\d{0,2}))?$/.exec(text);
  if (!match) return null;
  const whole = match[1]!.replace(/^0+(?=\d)/, '');
  const cents = (match[2] ?? '').padEnd(2, '0');
  if (whole === '0' && cents === '00') return null;
  return `${whole}.${cents}`;
}

/** Same rule as the web `code_label` filter: WALLET_TRANSFER or transfer.posted -> "Wallet transfer". */
export function codeLabel(value: string): string {
  const text = value.replace(/[_.]/g, ' ').trim();
  return text ? text[0]!.toUpperCase() + text.slice(1).toLowerCase() : '';
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}

/** Compare dotted versions. Returns -1, 0 or 1. Non-numeric parts count as 0. */
export function compareVersions(a: string, b: string): number {
  const left = a.split('.').map((part) => Number.parseInt(part, 10) || 0);
  const right = b.split('.').map((part) => Number.parseInt(part, 10) || 0);
  for (let index = 0; index < Math.max(left.length, right.length); index += 1) {
    const difference = (left[index] ?? 0) - (right[index] ?? 0);
    if (difference !== 0) return difference > 0 ? 1 : -1;
  }
  return 0;
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function isEmail(value: string): boolean {
  return EMAIL.test(value.trim());
}

/** Shorten long blockchain addresses for list rows, keeping both ends visible. */
export function shortAddress(value: string): string {
  return value.length > 20 ? `${value.slice(0, 10)}...${value.slice(-8)}` : value;
}

/** Format integer minor units ("1234" -> "12.34") without floating point. */
export function formatMinor(minor: number): string {
  const sign = minor < 0 ? '-' : '';
  const value = Math.abs(Math.trunc(minor));
  const whole = Math.floor(value / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return `${sign}${whole}.${(value % 100).toString().padStart(2, '0')}`;
}

/**
 * Approximate local amount for USD minor units, using a decimal rate string.
 * Integer math on scaled values avoids float drift; the result is display-only.
 */
export function localEstimate(usdMinor: number, perUsd: string, currency: string, digits = 2): string | null {
  const match = /^(\d+)(?:\.(\d{1,10}))?$/.exec(perUsd);
  if (!match || !Number.isSafeInteger(usdMinor)) return null;
  const scale = 10n ** 10n;
  const rateScaled = BigInt(match[1]!) * scale + BigInt((match[2] ?? '').padEnd(10, '0'));
  // usdMinor / 100 * rate, expressed in local minor units of `digits` decimals.
  const numerator = BigInt(usdMinor) * rateScaled * 10n ** BigInt(digits);
  const denominator = 100n * scale;
  const rounded = (numerator * 2n + denominator) / (2n * denominator);
  const negative = rounded < 0n;
  const absolute = negative ? -rounded : rounded;
  const divisor = 10n ** BigInt(digits);
  const whole = (absolute / divisor).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  const fraction = digits > 0 ? `.${(absolute % divisor).toString().padStart(digits, '0')}` : '';
  return `${negative ? '-' : ''}${whole}${fraction} ${currency}`;
}
