import * as LocalAuthentication from 'expo-local-authentication';

import { confirmWithBiometrics } from '../src/auth/biometrics';

jest.mock('expo-local-authentication', () => ({
  hasHardwareAsync: jest.fn(),
  isEnrolledAsync: jest.fn(),
  authenticateAsync: jest.fn(),
}));

const mocked = LocalAuthentication as jest.Mocked<typeof LocalAuthentication>;

describe('confirmWithBiometrics', () => {
  beforeEach(() => jest.resetAllMocks());

  it('reports unavailable without prompting when nothing is enrolled', async () => {
    mocked.hasHardwareAsync.mockResolvedValue(true);
    mocked.isEnrolledAsync.mockResolvedValue(false);
    await expect(confirmWithBiometrics('Confirm')).resolves.toBe('unavailable');
    expect(mocked.authenticateAsync).not.toHaveBeenCalled();
  });

  it('passes and fails with the prompt result', async () => {
    mocked.hasHardwareAsync.mockResolvedValue(true);
    mocked.isEnrolledAsync.mockResolvedValue(true);
    mocked.authenticateAsync.mockResolvedValueOnce({ success: true });
    await expect(confirmWithBiometrics('Confirm')).resolves.toBe('passed');
    mocked.authenticateAsync.mockResolvedValueOnce({ success: false, error: 'user_cancel' });
    await expect(confirmWithBiometrics('Confirm')).resolves.toBe('failed');
  });
});
