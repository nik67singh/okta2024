import { SxProps, Theme } from '@mui/material';
import { Spacing3 } from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: 'flex',
    height: '100vh',
    width: '100vw',
    minHeight: 0,
    overflow: 'hidden',
    h4: {
      paddingBlock: Spacing3,
    },
  },
  chat: {
    display: 'flex',
    flexDirection: 'column',
    flexGrow: 1,
    height: '100%',
    minHeight: 0,
  },
};
