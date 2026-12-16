import { FC, ReactNode } from 'react';
// Odyssey Dialog does not support custom width or gradient backgrounds,
// which the welcome/dexOnSlack variants both need.
import { Dialog } from '@mui/material';
import { Box } from '@okta/odyssey-react-mui';
import { WelcomeModal } from './components/WelcomeModal';
import { DexOnSlackModal } from './components/DexOnSlackModal';
import { backdropSx, dialogSx, paperSx, styles } from './Modal.styles';

export namespace Modal {
  export type Variant = 'default' | 'welcome' | 'dexOnSlack' | 'search';

  export interface Props {
    variant?: Variant;
    isOpen: boolean;
    onClose: () => void;
    // Shifts the dialog's centering area right, e.g. to center beside a sidebar.
    offsetLeft?: number;
    ariaLabel?: string;
    children: ReactNode;
  }
}

const ModalComponent: FC<Modal.Props> = ({
  variant = 'default',
  isOpen,
  onClose,
  offsetLeft,
  ariaLabel,
  children,
}) => (
  <Dialog
    open={isOpen}
    onClose={onClose}
    aria-label={ariaLabel}
    sx={{ ...dialogSx[variant], ...(offsetLeft ? { left: offsetLeft } : {}) }}
    PaperProps={{ sx: paperSx[variant] }}
    BackdropProps={{ sx: backdropSx[variant] }}
  >
    <Box sx={styles.container[variant]}>{children}</Box>
  </Dialog>
);

export const Modal = Object.assign(ModalComponent, {
  Welcome: WelcomeModal,
  DexOnSlack: DexOnSlackModal,
});
