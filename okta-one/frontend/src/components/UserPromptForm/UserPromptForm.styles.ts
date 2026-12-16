import { ConversationMaxWidth } from '@/tokens';
import { SxProps, Theme } from '@mui/material';
import { Spacing1 } from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: 'grid',
    justifyItems: 'center',
    gap: Spacing1,
    maxWidth: ConversationMaxWidth,
    margin: '0 auto',
    textAlign: 'center',
  },
};
