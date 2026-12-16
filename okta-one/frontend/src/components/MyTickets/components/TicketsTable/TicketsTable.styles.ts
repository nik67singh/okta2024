import { CSSProperties } from 'react';
import { SxProps, Theme } from '@mui/material';
import {
  HueBlue700,
  HueNeutral600,
  Spacing2,
  Spacing3,
  Spacing8,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  cardMetaRow: {
    display: 'flex',
    alignItems: 'center',
    gap: Spacing2,
    marginBottom: Spacing3,
  },
  cardMetaDate: {
    color: HueNeutral600,
  },
  externalLinkIcon: {
    fontSize: '0.9em',
    verticalAlign: 'middle',
    marginLeft: '0.25em',
  },
  errorState: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    textAlign: 'center',
    paddingTop: Spacing8,
    paddingBottom: Spacing8,
  },
};

export const ticketLinkStyle: CSSProperties = {
  fontWeight: 600,
  textDecoration: 'none',
  color: HueBlue700,
};

export const linkButtonStyle: CSSProperties = {
  background: 'none',
  border: 'none',
  padding: 0,
  cursor: 'pointer',
  color: HueBlue700,
  textDecoration: 'underline',
  font: 'inherit',
};
