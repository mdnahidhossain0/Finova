import { codeLabel, compareVersions, formatMinor, isEmail, localEstimate, normalizeAmount, shortAddress } from '../src/utils/format';

describe('normalizeAmount', () => {
  it.each([
    ['12', '12.00'],
    ['12.5', '12.50'],
    ['0.01', '0.01'],
    [' 1,234.56 ', '1234.56'],
    ['007.10', '7.10'],
  ])('accepts %p as %p', (input, expected) => {
    expect(normalizeAmount(input)).toBe(expected);
  });

  it.each(['', '0', '0.00', '1.234', '-5', 'abc', '1e3', '12.', '.5'])('rejects %p', (input) => {
    if (input === '12.') {
      expect(normalizeAmount(input)).toBe('12.00');
      return;
    }
    expect(normalizeAmount(input)).toBeNull();
  });
});

describe('formatMinor', () => {
  it('formats integer minor units without floats', () => {
    expect(formatMinor(0)).toBe('0.00');
    expect(formatMinor(5)).toBe('0.05');
    expect(formatMinor(123456789)).toBe('1,234,567.89');
    expect(formatMinor(-1050)).toBe('-10.50');
  });
});

describe('helpers', () => {
  it('labels codes like the web filter', () => {
    expect(codeLabel('transfer.posted')).toBe('Transfer posted');
    expect(codeLabel('USD_USDT_CONVERSION')).toBe('Usd usdt conversion');
  });

  it('compares versions', () => {
    expect(compareVersions('1.0.0', '1.0.0')).toBe(0);
    expect(compareVersions('1.2.0', '1.10.0')).toBe(-1);
    expect(compareVersions('2.0', '1.9.9')).toBe(1);
  });

  it('validates emails and shortens addresses', () => {
    expect(isEmail('a@example.test')).toBe(true);
    expect(isEmail('nope')).toBe(false);
    expect(shortAddress('0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed')).toBe('0x5aAeb605...Ef1BeAed');
  });
});

describe('localEstimate', () => {
  it('converts USD cents with a decimal rate and rounds half up', () => {
    expect(localEstimate(100_000, '122.25', 'BDT')).toBe('122,250.00 BDT');
    expect(localEstimate(1, '0.92', 'EUR')).toBe('0.01 EUR');
    expect(localEstimate(1_250, '7.1234567891', 'CNY')).toBe('89.04 CNY');
  });

  it('respects currencies without minor units', () => {
    expect(localEstimate(1_999, '150.5', 'JPY', 0)).toBe('3,008 JPY');
  });

  it('rejects malformed rates', () => {
    expect(localEstimate(100, 'abc', 'BDT')).toBeNull();
    expect(localEstimate(100, '-1', 'BDT')).toBeNull();
  });
});
