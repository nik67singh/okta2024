import { render } from '@testing-library/react';
import { Notification } from './Notification';

describe('Notification', () => {
  it('should match snapshot for error type', () => {
    const { asFragment } = render(
      <Notification type="error">
        Something went wrong. Please try again.
      </Notification>
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('should match snapshot for info type', () => {
    const { asFragment } = render(
      <Notification type="info">Here is some helpful information.</Notification>
    );
    expect(asFragment()).toMatchSnapshot();
  });
});
