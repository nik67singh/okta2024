import { OdysseyProvider } from '@okta/odyssey-react-mui';
import type { Preview, ReactRenderer } from '@storybook/nextjs-vite';
import { PartialStoryFn } from 'storybook/internal/types';

const preview: Preview = {
  parameters: {
    controls: {
      matchers: {
        color: /(background|color)$/i,
        date: /Date$/i,
      },
    },
    a11y: {
      test: 'todo',
    },
    options: {
      storySort: {
        order: ['Docs', ['Welcome']],
      },
    },
  },
  decorators: [
    (Story: PartialStoryFn<ReactRenderer>) => (
      <OdysseyProvider>
        <Story />
      </OdysseyProvider>
    ),
  ],
};

export default preview;
