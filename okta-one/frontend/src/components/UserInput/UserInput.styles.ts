import { SxProps, Theme } from '@mui/material';
import {
  HueNeutralWhite,
  HueNeutral300,
  HueNeutral600,
  HueNeutral900,
  HueRed600,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    width: '100%',
    '@keyframes borderFlow': {
      '0%': { backgroundPosition: '0% 50%' },
      '100%': { backgroundPosition: '200% 50%' },
    },
    '@keyframes waveformPulse': {
      '0%, 100%': { transform: 'scaleY(0.25)', opacity: 0.5 },
      '50%': { transform: 'scaleY(1)', opacity: 1 },
    },
    // Gray out the whole composer while it's disabled (e.g. a HITL approval
    // card is awaiting a decision, or a response is streaming) so it reads as
    // unavailable, not just unsubmittable.
    '&:has(textarea:disabled)': {
      opacity: 0.5,
    },
    '&:has(textarea:disabled) .input-wrapper': {
      backgroundImage: `linear-gradient(${HueNeutralWhite}, ${HueNeutralWhite}), linear-gradient(${HueNeutral300}, ${HueNeutral300})`,
      animation: 'none',
    },
    '&:has(textarea:disabled) textarea': {
      cursor: 'default',
      '&:hover': {
        cursor: 'not-allowed',
      },
    },
    '&:has(textarea:disabled) .input-wrapper:focus-within': {
      boxShadow: 'none',
    },
    form: {
      width: '100%',
      maxWidth: '100%',
      '& .input-wrapper': {
        position: 'relative',
        display: 'flex',
        flexDirection: 'column',
        width: '100%',
        borderRadius: '4px',
        border: '2px solid transparent',
        backgroundImage: `linear-gradient(${HueNeutralWhite}, ${HueNeutralWhite}), linear-gradient(to right, #43a8b4, #876bd6, #c4769c, #876bd6, #43a8b4)`,
        backgroundSize: '100% 100%, 200% 100%',
        backgroundOrigin: 'border-box',
        backgroundClip: 'padding-box, border-box',
        padding: '4px 12px',
        transition: 'box-shadow 0.2s ease-in-out',
        '&:focus-within': {
          boxShadow: '0 0 12px rgba(117, 73, 243, 0.4)',
          animation: 'borderFlow 4s linear infinite',
        },
      },
      '& textarea': {
        flex: 'none',
        width: '100%',
        boxSizing: 'border-box',
        resize: 'none',
        border: 'none',
        outline: 'none',
        background: 'transparent',
        font: 'inherit',
        lineHeight: '1.5',
        // paddingRight handled dynamically in the component based on button count
        padding: '8px 0',
        overflowY: 'hidden',
      },
    },
  },
  waveformContainer: {
    position: 'absolute',
    inset: 0,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '0 12px',
    // Reserve space for cancel + confirm buttons (same as two-button textarea padding)
    paddingRight: '96px',
    overflow: 'hidden',
    pointerEvents: 'none',
  },
};

// Returns sx for the button group container — vertically centered in single-line,
// pinned to the bottom-right in multi-line so buttons stay near the cursor.
export const getButtonContainerSx = (isMultiLine: boolean): SxProps<Theme> => ({
  position: 'absolute',
  right: '12px',
  display: 'flex',
  alignItems: 'center',
  gap: '4px',
  ...(isMultiLine
    ? { bottom: '4px' }
    : { top: '50%', transform: 'translateY(-50%)' }),
});

export const getWaveformBarSx = (index: number): SxProps<Theme> => ({
  flexShrink: 0,
  width: '3px',
  height: `${4 + Math.round(Math.abs(Math.sin(index * 0.3) * 8 + Math.sin(index * 0.7) * 6 + Math.cos(index * 0.5) * 4))}px`,
  borderRadius: '2px',
  backgroundColor: HueNeutral900,
  transformOrigin: 'center',
  animation: 'waveformPulse 0.8s ease-in-out infinite',
  animationDelay: `${(index * 43) % 800}ms`,
});

export const getCharCountSx = (count: number): SxProps<Theme> => ({
  display: 'block',
  textAlign: 'right',
  // paddingRight matches textarea paddingRight so the text aligns with the content edge
  paddingRight: '60px',
  paddingBottom: '4px',
  fontSize: '0.875rem',
  color: count > 1000 ? HueRed600 : HueNeutral600,
  transition: 'color 0.2s',
});
