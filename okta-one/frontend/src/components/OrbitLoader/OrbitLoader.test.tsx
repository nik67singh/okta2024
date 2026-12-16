import { render } from '@testing-library/react';
import { OrbitLoader } from './OrbitLoader';

describe('OrbitLoader', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(<OrbitLoader />);
    expect(asFragment()).toMatchSnapshot();
  });
});
