import { SxProps, Theme } from '@mui/material';
import {
  Spacing6,
  BorderRadiusMain,
  BorderRadiusOuter,
  ShadowScale1,
  HueNeutralWhite,
  HueBlue200,
} from '@okta/odyssey-design-tokens';
import { OktaOnePurpleLight } from '@/tokens';
import { Modal } from './Modal';

const basePaperSx: SxProps<Theme> = {
  borderRadius: BorderRadiusMain,
};

export const paperSx: Record<Modal.Variant, SxProps<Theme>> = {
  default: basePaperSx,
  welcome: {
    ...basePaperSx,
    minWidth: 560,
    backgroundImage: `linear-gradient(to bottom, ${OktaOnePurpleLight}, ${HueNeutralWhite})`,
  },
  dexOnSlack: {
    ...basePaperSx,
    minWidth: 700,
    overflow: 'hidden',
  },
  search: {
    ...basePaperSx,
    width: 569,
    maxWidth: 'calc(100% - 32px)',
    borderRadius: BorderRadiusOuter,
    boxShadow: ShadowScale1,
    overflow: 'hidden',
  },
};

export const dialogSx: Record<Modal.Variant, Record<string, unknown>> = {
  default: {},
  welcome: {},
  dexOnSlack: {},
  // Top-anchored so the box doesn't shift as results change its height.
  search: {
    '& .MuiDialog-container': {
      alignItems: 'flex-start',
      paddingTop: '26vh',
    },
  },
};

export const backdropSx: Record<Modal.Variant, SxProps<Theme>> = {
  default: {},
  welcome: {},
  dexOnSlack: {},
  search: { backgroundColor: 'transparent' },
};

const baseContainer: SxProps<Theme> = {
  padding: Spacing6,
};

// Reproduces the Figma "glow" ellipses (radial gradient, opaque to
// transparent) as layered CSS backgrounds instead of raster assets.
const dexOnSlackBackground = [
  'radial-gradient(ellipse 380px 352px at -40px -40px, rgba(255, 235, 200, 0.75), transparent 70%)',
  'radial-gradient(ellipse 300px 329px at calc(100% + 60px) 0px, rgba(244, 207, 207, 0.65), transparent 70%)',
  'radial-gradient(ellipse 760px 500px at 50% -100px, rgba(229, 213, 240, 0.6), transparent 70%)',
  'linear-gradient(180deg, #ffe8c5 0%, #f7dfdc 47%, #e9ddf2 100%)',
].join(', ');

export const styles: { container: Record<Modal.Variant, SxProps<Theme>> } = {
  container: {
    default: baseContainer,
    welcome: {
      ...baseContainer,
      position: 'relative',
      background: `linear-gradient(180deg, ${HueBlue200} 0%, ${HueNeutralWhite} 100%)`,
    },
    dexOnSlack: {
      ...baseContainer,
      position: 'relative',
      background: dexOnSlackBackground,
    },
    search: {},
  },
};
