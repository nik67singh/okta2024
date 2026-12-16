import { useState } from 'react';
import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Box, Button, Heading4, Paragraph } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';
import { Modal } from './Modal';

const meta = {
  title: 'Components/Modal',
  component: Modal,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
  decorators: [
    (Story) => (
      <Box sx={{ padding: Spacing4 }}>
        <Story />
      </Box>
    ),
  ],
} satisfies Meta<typeof Modal>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  render: () => {
    const [isOpen, setIsOpen] = useState(false);
    return (
      <>
        <Button
          label="Open Modal"
          variant="secondary"
          onClick={() => setIsOpen(true)}
        />
        <Modal isOpen={isOpen} onClose={() => setIsOpen(false)}>
          <Heading4>Custom Modal</Heading4>
          <Paragraph>
            Any content can be passed as children when no variant fits.
          </Paragraph>
        </Modal>
      </>
    );
  },
  args: {
    isOpen: false,
    onClose: () => {},
    children: null,
  },
};

export const Welcome: Story = {
  render: () => {
    const [isOpen, setIsOpen] = useState(false);
    return (
      <>
        <Button
          label="Show Welcome"
          variant="secondary"
          onClick={() => setIsOpen(true)}
        />
        <Modal.Welcome
          isOpen={isOpen}
          onClose={() => setIsOpen(false)}
          onNext={() => setIsOpen(false)}
          userName="Aria"
        />
      </>
    );
  },
  args: {
    isOpen: false,
    onClose: () => {},
    children: null,
  },
};

export const DexOnSlack: Story = {
  render: () => {
    const [isOpen, setIsOpen] = useState(false);
    return (
      <>
        <Button
          label="Show Dex on Slack"
          variant="secondary"
          onClick={() => setIsOpen(true)}
        />
        <Modal.DexOnSlack
          isOpen={isOpen}
          onClose={() => setIsOpen(false)}
          onTryDexOnSlack={() => setIsOpen(false)}
        />
      </>
    );
  },
  args: {
    isOpen: false,
    onClose: () => {},
    children: null,
  },
};
