jest.mock('expo-constants', () => ({ __esModule: true, default: { expoConfig: { version: '1.0.0', extra: { apiBaseUrl: 'https://api.example.test', variant: 'production' } } } }));

import { resolveApiBaseUrl } from '../src/config';

describe('resolveApiBaseUrl', () => {
  it('keeps only the origin of an https URL', () => {
    expect(resolveApiBaseUrl('https://api.example.test/some/path', 'production')).toBe('https://api.example.test');
  });

  it('rejects plain http outside the local variant', () => {
    expect(() => resolveApiBaseUrl('http://api.example.test', 'production')).toThrow('https');
    expect(() => resolveApiBaseUrl('http://127.0.0.1:8000', 'preview')).toThrow('https');
  });

  it('allows http only to loopback or emulator hosts in the local variant', () => {
    expect(resolveApiBaseUrl('http://127.0.0.1:8000', 'local')).toBe('http://127.0.0.1:8000');
    expect(resolveApiBaseUrl('http://10.0.2.2:8000', 'local')).toBe('http://10.0.2.2:8000');
    expect(() => resolveApiBaseUrl('http://192.168.1.5:8000', 'local')).toThrow('https');
  });

  it('requires a value', () => {
    expect(() => resolveApiBaseUrl(undefined, 'production')).toThrow('not configured');
  });
});
