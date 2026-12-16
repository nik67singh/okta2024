import { SxProps, Theme } from '@mui/material';
import {
  Spacing4,
  Spacing6,
  BorderRadiusMain,
  TypographyFamilyAeonik,
  TypographyStyleNormal,
} from '@okta/odyssey-design-tokens';

const TILE_SIZE = 108;

export const styles: Record<string, SxProps<Theme>> = {
  closeButton: {
    position: 'absolute',
    top: Spacing4,
    right: Spacing4,
  },
  content: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    textAlign: 'center',
    gap: Spacing6,
  },
  tileRow: {
    display: 'flex',
    alignItems: 'center',
    gap: Spacing4,
  },
  tile: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    width: TILE_SIZE,
    height: TILE_SIZE,
    borderRadius: BorderRadiusMain,
    backgroundColor: 'rgba(255, 255, 255, 0.47)',
    border: '1px solid rgba(255, 255, 255, 0.84)',
    boxShadow: '0px 7px 11px -3px rgba(110, 80, 106, 0.14)',
  },
  plusIcon: {
    color: 'rgba(255, 255, 255, 0.91)',
    fontSize: Spacing6,
  },
  list: {
    width: 'fit-content',
    margin: 0,
    textAlign: 'left',
    fontFamily: TypographyFamilyAeonik,
    fontWeight: TypographyStyleNormal,
    lineHeight: '2rem',
    paddingInlineStart: Spacing4,
  },
};
