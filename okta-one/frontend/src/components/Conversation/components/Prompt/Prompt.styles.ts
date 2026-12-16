import { SxProps, Theme } from '@mui/material';
import {
  Spacing3,
  HueBlue50,
  BorderRadiusMain,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    alignSelf: 'flex-end',
    maxWidth: '75%',
    backgroundColor: HueBlue50,
    borderRadius: BorderRadiusMain,
    padding: Spacing3,
    '& p': {
      marginBlockEnd: 0,
    },
  },
};
