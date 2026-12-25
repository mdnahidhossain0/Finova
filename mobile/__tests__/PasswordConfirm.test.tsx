import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { PasswordConfirm } from '../src/components/PasswordConfirm';
import { confirmWithBiometrics } from '../src/auth/biometrics';

jest.mock('../src/auth/biometrics', () => ({ confirmWithBiometrics: jest.fn() }));
jest.mock('expo-network', () => ({ useNetworkState: () => ({ isConnected: true, isInternetReachable: true }) }));

const biometrics = confirmWithBiometrics as jest.MockedFunction<typeof confirmWithBiometrics>;

async function setup(onConfirm = jest.fn().mockResolvedValue(undefined)) {
  await render(
    <PasswordConfirm visible title="Confirm transfer" summary="Send 5.00 USDT." confirmLabel="Send now" onConfirm={onConfirm} onCancel={jest.fn()} />,
  );
  return onConfirm;
}

describe('PasswordConfirm', () => {
  beforeEach(() => biometrics.mockReset());

  it('requires a password before anything else', async () => {
    const onConfirm = await setup();
    await fireEvent.press(screen.getByRole('button', { name: 'Send now' }));
    expect(await screen.findByText('Enter your password.')).toBeTruthy();
    expect(biometrics).not.toHaveBeenCalled();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it('runs biometrics, then sends the password', async () => {
    biometrics.mockResolvedValue('passed');
    const onConfirm = await setup();
    await fireEvent.changeText(screen.getByLabelText('Password'), 'secret-pass');
    await fireEvent.press(screen.getByRole('button', { name: 'Send now' }));
    await waitFor(() => expect(onConfirm).toHaveBeenCalledWith('secret-pass'));
  });

  it('stops when biometrics fail', async () => {
    biometrics.mockResolvedValue('failed');
    const onConfirm = await setup();
    await fireEvent.changeText(screen.getByLabelText('Password'), 'secret-pass');
    await fireEvent.press(screen.getByRole('button', { name: 'Send now' }));
    expect(await screen.findByText('Biometric check was cancelled or failed.')).toBeTruthy();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it('still asks for the password when the device has no biometrics', async () => {
    biometrics.mockResolvedValue('unavailable');
    const onConfirm = await setup();
    await fireEvent.changeText(screen.getByLabelText('Password'), 'secret-pass');
    await fireEvent.press(screen.getByRole('button', { name: 'Send now' }));
    await waitFor(() => expect(onConfirm).toHaveBeenCalledWith('secret-pass'));
  });
});
