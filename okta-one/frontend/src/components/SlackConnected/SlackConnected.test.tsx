import { render } from '@testing-library/react';
import { SlackConnected } from './SlackConnected';

describe('SlackConnected', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(
      <SlackConnected returnToSlackHandler={() => {}} />
    );
    expect(asFragment()).toMatchSnapshot();
  });
});
