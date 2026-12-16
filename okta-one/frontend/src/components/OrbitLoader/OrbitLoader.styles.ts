import { OktaOnePurple } from '@/tokens';
import { SxProps, Theme } from '@mui/material';

const DOT_BASE: SxProps<Theme> = {
  position: 'absolute',
  width: '4px',
  height: '4px',
  borderRadius: '50%',
  backgroundColor: OktaOnePurple,
  animation: 'orbitBreathe 3s ease-in-out infinite',
  '@media (prefers-reduced-motion: reduce)': {
    animation: 'none',
  },
};

export const styles: Record<string, SxProps<Theme>> = {
  '@keyframes orbitSpin': {
    '0%': { transform: 'rotate(0deg)' },
    '100%': { transform: 'rotate(360deg)' },
  },
  '@keyframes orbitBreathe': {
    '0%, 100%': { transform: 'scale(0.8)' },
    '50%': { transform: 'scale(1.2)' },
  },

  container: {
    display: 'inline-block',
    width: '18px',
    height: '18px',
    position: 'relative',
    flexShrink: 0,
    animation: 'orbitSpin 3s linear infinite',
    '@keyframes orbitSpin': {
      '0%': { transform: 'rotate(0deg)' },
      '100%': { transform: 'rotate(360deg)' },
    },
    '@keyframes orbitBreathe': {
      '0%, 100%': { transform: 'scale(0.8)' },
      '50%': { transform: 'scale(1.2)' },
    },
    '@media (prefers-reduced-motion: reduce)': {
      animation: 'none',
    },
  },

  containerLg: {
    display: 'inline-block',
    width: '24px',
    height: '24px',
    position: 'relative',
    flexShrink: 0,
    animation: 'orbitSpin 3s linear infinite',
    '@keyframes orbitSpin': {
      '0%': { transform: 'rotate(0deg)' },
      '100%': { transform: 'rotate(360deg)' },
    },
    '@keyframes orbitBreathe': {
      '0%, 100%': { transform: 'scale(0.8)' },
      '50%': { transform: 'scale(1.2)' },
    },
    '@media (prefers-reduced-motion: reduce)': {
      animation: 'none',
    },
  },

  dot1: {
    ...DOT_BASE,
    top: 0,
    left: 'calc(50% - 2px)',
    opacity: 1,
  },
  dot2: {
    ...DOT_BASE,
    bottom: '1px',
    left: '1px',
    opacity: 0.5,
    animationDelay: '1s',
  },
  dot3: {
    ...DOT_BASE,
    bottom: '1px',
    right: '1px',
    opacity: 0.25,
    animationDelay: '2s',
  },
};
