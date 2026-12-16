import { SxProps, Theme } from '@mui/material';
import {
  Spacing2,
  Spacing3,
  HueRed50,
  HueRed700,
  HueBlue50,
  HueBlue700,
  BorderRadiusMain,
} from '@okta/odyssey-design-tokens';

const base: SxProps<Theme> = {
  alignSelf: 'flex-start',
  width: '100%',
  borderRadius: BorderRadiusMain,
  padding: Spacing3,
  display: 'flex',
  flexDirection: 'row',
  alignItems: 'center',
  gap: Spacing2,
};

export const styles: { root: Record<'error' | 'info', SxProps<Theme>> } = {
  root: {
    error: {
      ...base,
      backgroundColor: HueRed50,
      color: HueRed700,
      '& p': { color: HueRed700, marginBlockEnd: 0 },
    },
    info: {
      ...base,
      backgroundColor: HueBlue50,
      color: HueBlue700,
      '& p': { color: HueBlue700, marginBlockEnd: 0 },
    },
  },
};
