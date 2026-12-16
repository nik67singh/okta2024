import { ConversationMaxWidth } from '@/tokens';
import { SxProps, Theme } from '@mui/material';
import { HueNeutral600 } from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    maxWidth: ConversationMaxWidth,
    margin: '0 auto',
    color: HueNeutral600,
    textAlign: 'left',
    paddingInline: '12px',
    paddingBlock: '8px',
    a: {
      color: HueNeutral600,
    },
  },
};
