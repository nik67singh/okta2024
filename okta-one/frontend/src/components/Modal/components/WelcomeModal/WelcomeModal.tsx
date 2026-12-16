'use client';

import { FC } from 'react';
import { Box, Button, Heading3, Paragraph } from '@okta/odyssey-react-mui';
import { CloseIcon } from '@okta/odyssey-react-mui/icons';
import { DexLogo } from '@/components/DexLogo';
import { Modal } from '../../Modal';
import { styles } from './WelcomeModal.styles';

export namespace WelcomeModal {
  export interface Props {
    isOpen: boolean;
    onClose: () => void;
    onNext: () => void;
    userName?: string | null;
  }
}

export const WelcomeModal: FC<WelcomeModal.Props> = ({
  isOpen,
  onClose,
  onNext,
  userName,
}) => {
  const firstName = userName?.split(' ')[0] ?? 'there';

  return (
    <Modal variant="welcome" isOpen={isOpen} onClose={onClose}>
      <Box sx={styles.closeButton}>
        <Button
          variant="floating"
          startIcon={<CloseIcon />}
          ariaLabel="Close"
          onClick={onClose}
        />
      </Box>
      <Box sx={styles.content}>
        <Box>
          <Heading3 variant="h1">{firstName}, I am Dex</Heading3>
          <Paragraph color="textSecondary">Your new teammate.</Paragraph>
        </Box>
        <DexLogo size={140} isAnimated />
        <Box sx={styles.body}>
          <Paragraph>
            I bring the employee experience together and save you time by:
          </Paragraph>
          <Box component="ul" sx={styles.list}>
            <li>Answering IT, People, and Travel &amp; Expense questions</li>
            <li>Creating incidents and HR tickets on your behalf</li>
          </Box>
        </Box>
      </Box>
      <Box sx={styles.footer}>
        <Button label="Next" variant="primary" onClick={onNext} />
      </Box>
    </Modal>
  );
};
