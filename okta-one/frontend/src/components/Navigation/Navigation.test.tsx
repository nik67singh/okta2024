import { render } from '@testing-library/react';
import { Navigation } from './Navigation';
import { SHARED_PROPS } from './data.mock';

describe('Navigation', () => {
  it('should match is loading snapshot', () => {
    const { asFragment } = render(
      <Navigation {...SHARED_PROPS} isLoading={true} />
    );
    expect(asFragment()).toMatchSnapshot();
  });
  it('should match is loaded snapshot', () => {
    const { asFragment } = render(
      <Navigation {...SHARED_PROPS} isLoading={false} />
    );
    expect(asFragment()).toMatchSnapshot();
  });
});
