import { SxProps, Theme } from '@mui/material';
import {
  BorderColorPrimaryControl,
  Spacing4,
  Spacing5,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    textAlign: 'left',
    paddingBlock: Spacing5,
    '& p': {
      marginBlockStart: 0,
      marginBlockEnd: Spacing4,
      '&:last-child': {
        marginBlockEnd: 0,
      },
    },
  },
  isStreaming: {
    '& p:last-child::after': {
      content: '""',
      height: '1rem',
      width: '0.5rem',
      backgroundColor: BorderColorPrimaryControl,
      display: 'inline-block',
    },
  },
};
