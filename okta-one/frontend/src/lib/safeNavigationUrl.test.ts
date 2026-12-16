import { toSafeNavigationUrl } from './safeNavigationUrl';

describe('toSafeNavigationUrl', () => {
  it('accepts absolute https URLs', () => {
    expect(toSafeNavigationUrl('https://okta.com/path?q=1')).toBe(
      'https://okta.com/path?q=1'
    );
  });

  it('accepts absolute http URLs', () => {
    expect(toSafeNavigationUrl('http://localhost:3000/docs')).toBe(
      'http://localhost:3000/docs'
    );
  });

  it('rejects javascript scheme', () => {
    expect(toSafeNavigationUrl('javascript:alert(1)')).toBeNull();
  });

  it('rejects data scheme', () => {
    expect(
      toSafeNavigationUrl('data:text/html;base64,PHNjcmlwdD4=')
    ).toBeNull();
  });

  it('rejects protocol-relative URLs', () => {
    expect(toSafeNavigationUrl('//evil.okta.com')).toBeNull();
  });

  it('rejects backslash-prefixed URLs', () => {
    expect(toSafeNavigationUrl('\\\\evil.okta.com')).toBeNull();
  });

  it('rejects leading-whitespace javascript payloads', () => {
    expect(toSafeNavigationUrl('   javascript:alert(1)')).toBeNull();
  });

  it('allows root-relative links only when explicitly enabled', () => {
    expect(toSafeNavigationUrl('/dashboard/settings')).toBeNull();
    expect(
      toSafeNavigationUrl('/dashboard/settings', { allowRootRelative: true })
    ).toBe('/dashboard/settings');
  });
});
