import { CSSProperties } from 'react';
import { SxProps, Theme } from '@mui/material';
import { Spacing6 } from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: '100vh',
    textAlign: 'center',
    gap: Spacing6,
    marginInline: 'auto',
    paddingInline: Spacing6,
  },
};

export const imageStyles: Record<string, CSSProperties> = {
  hero: {
    display: 'block',
    margin: '0 auto',
    height: '80px',
    width: 'auto',
  },
};
