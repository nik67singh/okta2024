import { CSSProperties } from 'react';
import { SxProps, Theme } from '@mui/material';
import {
  BorderRadiusMain,
  HueNeutral900,
  HueNeutralWhite,
  Spacing2,
  Spacing3,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: 'flex',
    alignItems: 'center',
    gap: Spacing2,
    '> span': {
      marginBlockEnd: 0,
    },
    a: {
      color: 'white!important',
    },
  },
};

export const triggerStyle: CSSProperties = {
  position: 'relative',
  display: 'inline-block',
  textDecoration: 'underline',
  cursor: 'pointer',
};

export const popoverStyle: CSSProperties = {
  position: 'fixed',
  inset: 'auto',
  transform: 'translateX(-50%) translateY(calc(-100% - 8px))',
  backgroundColor: HueNeutral900,
  color: HueNeutralWhite,
  borderRadius: BorderRadiusMain,
  padding: Spacing3,
  minWidth: 'max-content',
  width: 'fit-content',
  border: 'none',
  overflow: 'visible',
};

export const popoverContentStyles: SxProps<Theme> = {
  display: 'flex',
  flexDirection: 'column',
  gap: Spacing2,
};

export const arrowStyle: CSSProperties = {
  position: 'absolute',
  bottom: '-5px',
  left: '50%',
  transform: 'translateX(-50%)',
  width: 0,
  height: 0,
  borderLeft: '5px solid transparent',
  borderRight: '5px solid transparent',
  borderTop: `5px solid ${HueNeutral900}`,
};
