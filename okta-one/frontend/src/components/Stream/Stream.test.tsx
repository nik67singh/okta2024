import { render } from '@testing-library/react';
import { Stream } from './Stream';

describe('Stream', () => {
  it('should match snapshot with text', () => {
    const { asFragment } = render(
      <Stream
        textArray={['Hello, ', 'world!']}
        isStreaming={false}
        isDone={true}
      />
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('should match snapshot with empty text', () => {
    const { asFragment } = render(
      <Stream textArray={[]} isStreaming={true} isDone={false} />
    );
    expect(asFragment()).toMatchSnapshot();
  });
});
