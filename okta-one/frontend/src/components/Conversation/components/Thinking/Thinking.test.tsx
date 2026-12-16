import { render } from '@testing-library/react';
import { Thinking } from './Thinking';

describe('Thinking', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(<Thinking />);
    expect(asFragment()).toMatchSnapshot();
  });
});
