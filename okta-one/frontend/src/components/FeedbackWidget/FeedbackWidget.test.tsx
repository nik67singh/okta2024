import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { FeedbackWidget } from './FeedbackWidget';

const mockOnSubmit = jest.fn().mockResolvedValue(undefined);

const defaultProps: FeedbackWidget.Props = {
  onSubmit: mockOnSubmit,
};

beforeEach(() => {
  mockOnSubmit.mockClear();
});

describe('FeedbackWidget', () => {
  it('renders idle state with thumbs up and thumbs down buttons', () => {
    render(<FeedbackWidget {...defaultProps} />);
    expect(screen.getByLabelText('Thumbs up')).toBeInTheDocument();
    expect(screen.getByLabelText('Thumbs down')).toBeInTheDocument();
  });

  it('submits thumbs up immediately without opening popover', async () => {
    render(<FeedbackWidget {...defaultProps} />);
    fireEvent.click(screen.getByLabelText('Thumbs up'));
    await waitFor(() => {
      expect(screen.getByText(/Thanks for your feedback/)).toBeInTheDocument();
    });
    expect(mockOnSubmit).toHaveBeenCalledWith({ helpful: true });
  });

  it('opens popover when thumbs down is clicked', () => {
    render(<FeedbackWidget {...defaultProps} />);
    fireEvent.click(screen.getByLabelText('Thumbs down'));
    expect(screen.getByText('What felt off?')).toBeInTheDocument();
  });

  it('send button is disabled until a reason or comment is provided', () => {
    render(<FeedbackWidget {...defaultProps} />);
    fireEvent.click(screen.getByLabelText('Thumbs down'));
    expect(screen.getByText('Send feedback')).toBeDisabled();
  });

  it('enables send button after selecting a reason', () => {
    render(<FeedbackWidget {...defaultProps} />);
    fireEvent.click(screen.getByLabelText('Thumbs down'));
    fireEvent.click(screen.getByText(/Not factually correct/));
    expect(screen.getByText('Send feedback')).not.toBeDisabled();
  });

  it('submits selected reasons and shows thanks message', async () => {
    render(<FeedbackWidget {...defaultProps} />);
    fireEvent.click(screen.getByLabelText('Thumbs down'));
    fireEvent.click(screen.getByText(/Not factually correct/));
    fireEvent.click(screen.getByText('Send feedback'));
    await waitFor(() => {
      expect(screen.getByText(/Thanks for your feedback/)).toBeInTheDocument();
    });
    expect(mockOnSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ reasons: ['Not factually correct'] })
    );
  });

  it('clicking away dismisses popover without submitting', async () => {
    render(
      <div>
        <FeedbackWidget {...defaultProps} />
        <div data-testid="outside">outside</div>
      </div>
    );
    fireEvent.click(screen.getByLabelText('Thumbs down'));
    expect(screen.getByText('What felt off?')).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByTestId('outside'));
    await waitFor(() => {
      expect(screen.queryByText('What felt off?')).not.toBeInTheDocument();
    });
    expect(mockOnSubmit).not.toHaveBeenCalled();
    expect(screen.getByLabelText('Thumbs up')).toBeInTheDocument();
  });
});
