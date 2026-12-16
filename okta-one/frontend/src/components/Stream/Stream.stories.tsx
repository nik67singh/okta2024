import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Stream } from './Stream';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';
import { useMockStream } from './useMockStream';
import { FC, useEffect } from 'react';

const Wrapper: FC = () => {
  const { isDone, isStreaming, textArray, startStream } = useMockStream();
  useEffect(() => {
    startStream();
  }, [startStream]);
  return (
    <Box
      sx={{
        padding: Spacing4,
      }}
    >
      <Stream textArray={textArray} isStreaming={isStreaming} isDone={isDone} />
    </Box>
  );
};

const meta = {
  title: 'Components/Stream',
  component: Stream,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
  decorators: () => <Wrapper />,
} satisfies Meta<typeof Stream>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: { textArray: [], isStreaming: true, isDone: false },
};
