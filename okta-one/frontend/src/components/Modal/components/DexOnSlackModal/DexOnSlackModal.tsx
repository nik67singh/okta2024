'use client';

import { FC } from 'react';
import { Box, Button, Heading3, Paragraph } from '@okta/odyssey-react-mui';
import { AddIcon, CloseIcon } from '@okta/odyssey-react-mui/icons';
import { DexLogo } from '@/components/DexLogo';
import { SlackLogo } from '@/assets/SlackLogo';
import { Modal } from '../../Modal';
import { styles } from './DexOnSlackModal.styles';

export namespace DexOnSlackModal {
  export interface Props {
    isOpen: boolean;
    onClose: () => void;
    onTryDexOnSlack: () => void;
  }
}

export const DexOnSlackModal: FC<DexOnSlackModal.Props> = ({
  isOpen,
  onClose,
  onTryDexOnSlack,
}) => (
  <Modal variant="dexOnSlack" isOpen={isOpen} onClose={onClose}>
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
        <Heading3 variant="h1">Dex now in Slack</Heading3>
        <Paragraph color="textSecondary">
          Digital co-workers in your daily workflow
        </Paragraph>
      </Box>
      <Box sx={styles.tileRow}>
        <Box sx={styles.tile}>
          <SlackLogo size={76} />
        </Box>
        <AddIcon sx={styles.plusIcon} />
        <Box sx={styles.tile}>
          <DexLogo size={70} isAnimated={false} />
        </Box>
      </Box>
      <Box component="ul" sx={styles.list}>
        <li>Answering IT, People, and Travel &amp; Expense questions</li>
        <li>Creating incidents and HR tickets on your behalf</li>
      </Box>
      <Button
        label="Try Dex on Slack"
        variant="primary"
        onClick={onTryDexOnSlack}
      />
    </Box>
  </Modal>
);
