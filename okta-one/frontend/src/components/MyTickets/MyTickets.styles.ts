import { SxProps, Theme } from '@mui/material';
import { ConversationMaxWidth } from '@/tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    width: '100%',
    height: '100%',
    overflowY: 'auto',
    // Left-align the PageTemplate title
    '& h1': {
      textAlign: 'left',
    },
  },
  inner: {
    width: '100%',
    maxWidth: ConversationMaxWidth,
    margin: '0 auto',
  },
};
