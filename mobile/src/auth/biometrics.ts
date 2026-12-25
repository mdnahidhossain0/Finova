import * as LocalAuthentication from 'expo-local-authentication';

export type BiometricResult = 'passed' | 'unavailable' | 'failed';

/**
 * Ask for device biometrics (or the device passcode) before a money-moving action.
 * This is an extra local check on top of the password the server requires: a device
 * without biometrics enrolled still needs the password, and passing here never
 * replaces it.
 */
export async function confirmWithBiometrics(promptMessage: string): Promise<BiometricResult> {
  const [hasHardware, enrolled] = await Promise.all([
    LocalAuthentication.hasHardwareAsync(),
    LocalAuthentication.isEnrolledAsync(),
  ]);
  if (!hasHardware || !enrolled) return 'unavailable';
  const result = await LocalAuthentication.authenticateAsync({
    promptMessage,
    cancelLabel: 'Cancel',
    disableDeviceFallback: false,
  });
  return result.success ? 'passed' : 'failed';
}
