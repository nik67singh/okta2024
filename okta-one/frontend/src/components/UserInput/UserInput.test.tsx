import { render } from '@testing-library/react';
import { UserInput } from './UserInput';

describe('UserInput', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(
      <UserInput onSubmit={() => {}} placeholder="Ask me anything" />
    );
    expect(asFragment()).toMatchSnapshot();
  });
});
