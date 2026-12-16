import { render } from '@testing-library/react';
import { Prompt } from './Prompt';

describe('Prompt', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(<Prompt>What is the weather today?</Prompt>);
    expect(asFragment()).toMatchSnapshot();
  });
});
