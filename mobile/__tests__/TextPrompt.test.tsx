import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { TextPrompt } from '../src/components/TextPrompt';

describe('TextPrompt', () => {
  it('starts from the initial value and submits the edited text', async () => {
    const onSubmit = jest.fn().mockResolvedValue(undefined);
    await render(
      <TextPrompt visible title="Rename chat" label="Chat name" initialValue="Old name" confirmLabel="Save" onSubmit={onSubmit} onCancel={jest.fn()} />,
    );

    const input = screen.getByLabelText('Chat name');
    expect(input.props.value).toBe('Old name');
    await fireEvent.changeText(input, 'New name');
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith('New name'));
  });

  it('shows the server error and stays open when submit fails', async () => {
    const onSubmit = jest.fn().mockRejectedValue(new Error('nope'));
    await render(
      <TextPrompt visible title="Open dispute" label="Reason" confirmLabel="Open dispute" error="Payment is not eligible for dispute." onSubmit={onSubmit} onCancel={jest.fn()} />,
    );

    await fireEvent.changeText(screen.getByLabelText('Reason'), 'Late');
    await fireEvent.press(screen.getByRole('button', { name: 'Open dispute' }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(screen.getByText('Payment is not eligible for dispute.')).toBeTruthy();
  });

  it('renders nothing while closed', async () => {
    await render(<TextPrompt visible={false} title="Hidden" label="Field" confirmLabel="Go" onSubmit={jest.fn()} onCancel={jest.fn()} />);
    expect(screen.queryByText('Hidden')).toBeNull();
  });
});
