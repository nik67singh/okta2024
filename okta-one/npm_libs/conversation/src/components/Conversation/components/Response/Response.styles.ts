import { SxProps, Theme } from '@mui/material';
import { Spacing3, Spacing4 } from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    alignSelf: 'flex-start',
    paddingBlock: Spacing3,
  },
  block: {
    display: 'flow-root',
    '& + &': {
      marginBlockStart: Spacing4,
    },
  },
};
