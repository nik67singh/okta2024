import { CSSProperties } from 'react';
import { SxProps, Theme } from '@mui/material';
import { Spacing8 } from '@okta/odyssey-design-tokens';

export const visuallyHidden: SxProps<Theme> = {
  position: 'absolute',
  width: '1px',
  height: '1px',
  padding: 0,
  margin: '-1px',
  overflow: 'hidden',
  clip: 'rect(0, 0, 0, 0)',
  whiteSpace: 'nowrap',
  border: 0,
};

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    textAlign: 'center',
    paddingBlock: Spacing8,
    '> button': {
      marginBlockStart: Spacing8,
    },
  },
  loginLoader: {
    marginBlock: Spacing8,
  },
};

export const imageStyles: Record<string, CSSProperties> = {
  logo: {
    display: 'block',
    margin: '0 auto',
    width: '60%',
    maxWidth: '320px',
  },
  dex: {
    display: 'block',
    margin: '0 auto',
    width: '100%',
    maxWidth: '420px',
  },
};
