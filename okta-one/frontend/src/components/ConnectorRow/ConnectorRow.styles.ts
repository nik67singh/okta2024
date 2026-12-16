import { SxProps, Theme } from '@mui/material';
import {
  Spacing2,
  Spacing4,
  BorderRadiusMain,
  BorderWidthMain,
  BorderStyleMain,
  BorderColorDisplay,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  wrapper: {
    display: 'flex',
    flexDirection: 'column',
    gap: Spacing2,
    width: '100%',
  },
  row: {
    display: 'flex',
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing4,
    width: '100%',
    padding: Spacing4,
    borderRadius: BorderRadiusMain,
    border: `${BorderWidthMain} ${BorderStyleMain} ${BorderColorDisplay}`,
  },
  logo: {
    flexShrink: 0,
    width: 48,
    height: 48,
    borderRadius: BorderRadiusMain,
  },
  placeholderLogo: {
    flexShrink: 0,
    width: 48,
    height: 48,
    borderRadius: BorderRadiusMain,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    color: '#fff',
    fontWeight: 600,
    fontSize: '1.25rem',
  },
  info: {
    display: 'flex',
    flexDirection: 'column',
    flex: 1,
    minWidth: 0,
  },
  badgeSlot: {
    marginInlineStart: Spacing2,
  },
  control: {
    flexShrink: 0,
  },
  skeletonLogo: {
    flexShrink: 0,
    borderRadius: BorderRadiusMain,
  },
  skeletonInfo: {
    display: 'flex',
    flexDirection: 'column',
    gap: Spacing2,
    flex: 1,
    minWidth: 0,
  },
};
