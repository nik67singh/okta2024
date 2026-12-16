import { render } from '@testing-library/react';
import { Sources } from './Sources';

const MOCK_SOURCES: Source[] = [
  {
    uri: 'https://example.okta.com/docs/pto-policy',
    title: 'PTO Policy',
  },
];

describe('Sources', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(<Sources sources={MOCK_SOURCES} />);
    expect(asFragment()).toMatchSnapshot();
  });

  it('does not render unsafe links as anchors', () => {
    const { container } = render(
      <Sources
        sources={[
          {
            uri: 'javascript:alert(1)',
            title: 'Unsafe source',
          },
        ]}
      />
    );

    const unsafeAnchor = container.querySelector('a[href^="javascript:"]');
    expect(unsafeAnchor).toBeNull();
  });
});
