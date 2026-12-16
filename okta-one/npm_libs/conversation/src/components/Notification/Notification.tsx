import { FC, ReactNode } from 'react';
import { Box, Paragraph } from '@okta/odyssey-react-mui';
import {
  DangerDiamondIcon,
  InformationCircleIcon,
} from '@okta/odyssey-react-mui/icons';
import { styles } from './Notification.styles';

export namespace Notification {
  export type Type = 'error' | 'info';

  export interface Props {
    children: ReactNode;
    type: Type;
  }
}

const ICON_MAP: Record<Notification.Type, FC> = {
  error: DangerDiamondIcon,
  info: InformationCircleIcon,
};

export const Notification: FC<Notification.Props> = ({ children, type }) => {
  const Icon = ICON_MAP[type];
  return (
    <Box sx={styles.root[type]}>
      <Icon />
      <Paragraph>{children}</Paragraph>
    </Box>
  );
};
