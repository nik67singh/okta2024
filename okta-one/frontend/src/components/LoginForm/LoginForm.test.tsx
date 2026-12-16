import { render } from '@testing-library/react';
import { LoginForm } from './LoginForm';

describe('LoginForm', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(<LoginForm loginHandler={() => {}} />);
    expect(asFragment()).toMatchSnapshot();
  });
});
