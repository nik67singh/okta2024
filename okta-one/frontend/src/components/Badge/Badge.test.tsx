import { render, screen } from '@testing-library/react';
import { Badge } from './Badge';

describe('Badge', () => {
  it('renders the provided text', () => {
    render(<Badge text="New" />);

    expect(screen.getByText('New')).toBeInTheDocument();
  });
});
