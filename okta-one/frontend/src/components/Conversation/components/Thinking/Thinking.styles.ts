import { SxProps, Theme } from '@mui/material';
import { Spacing3 } from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: 'flex',
    alignItems: 'center',
    gap: 2,
    padding: Spacing3,
  },
};
