import { navigateToLogin } from './page';

describe('LoginPage', () => {
  it('uses a top-level navigation for the cross-origin Okta redirect', () => {
    const assign = jest.fn();

    navigateToLogin({ assign });

    expect(assign).toHaveBeenCalledWith('/api/auth/login');
  });
});
