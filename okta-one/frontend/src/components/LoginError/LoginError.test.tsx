import { render } from '@testing-library/react';
import { LoginError } from './LoginError';

describe('LoginError', () => {
  it('should match missing_params snapshot', () => {
    const { asFragment } = render(<LoginError error="missing_params" />);
    expect(asFragment()).toMatchSnapshot();
  });
  it('should match server_error snapshot', () => {
    const { asFragment } = render(<LoginError error="server_error" />);
    expect(asFragment()).toMatchSnapshot();
  });
  it('should match unknown error snapshot', () => {
    const { asFragment } = render(
      <LoginError error={'unknown_error' as 'server_error'} />
    );
    expect(asFragment()).toMatchSnapshot();
  });
});
