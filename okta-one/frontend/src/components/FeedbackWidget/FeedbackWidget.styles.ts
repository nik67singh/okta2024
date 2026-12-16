import { SxProps, Theme } from '@mui/material';
import React from 'react';
import {
  Spacing1,
  Spacing2,
  Spacing3,
  Spacing4,
  HueBlue50,
  HueBlue700,
  HueNeutral200,
  HueNeutral500,
  HueNeutral700,
  BorderRadiusMain,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  // ── Feedback bar (idle + submitted) ───────────────────────────────────
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: Spacing2,
    mt: Spacing2,
  },
  label: {
    fontSize: '0.8125rem',
    color: HueNeutral500,
  },
  thumbButton: {
    background: 'none',
    border: 'none',
    cursor: 'pointer',
    padding: Spacing1,
    borderRadius: '50%',
    display: 'inline-flex',
    alignItems: 'center',
    color: HueNeutral500,
    '&:hover': { color: HueBlue700 },
    '&.selected': { color: HueBlue700 },
    '&:disabled': { cursor: 'not-allowed', opacity: 0.5 },
  } as SxProps<Theme>,
  thanksText: {
    fontSize: '0.8125rem',
    color: HueNeutral500,
    ml: Spacing1,
  },

  // ── Popover ───────────────────────────────────────────────────────────
  popoverWrapper: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: Spacing1,
  },
  popover: {
    position: 'fixed',
    backgroundColor: 'white',
    borderRadius: '12px',
    border: `1px solid ${HueNeutral200}`,
    boxShadow: '0 8px 32px rgba(0,0,0,0.12)',
    padding: Spacing4,
    width: '340px',
    display: 'flex',
    flexDirection: 'column',
    gap: Spacing3,
    zIndex: 1300,
  },
  popoverTitle: {
    fontWeight: 400,
    fontSize: '0.9375rem',
    color: HueNeutral500,
  },
  optionsList: {
    display: 'flex',
    flexDirection: 'column',
    gap: Spacing2,
  },
  option: {
    padding: `${Spacing2} ${Spacing3}`,
    borderRadius: BorderRadiusMain,
    border: `1px solid ${HueNeutral200}`,
    background: 'none',
    cursor: 'pointer',
    textAlign: 'left',
    fontSize: '0.875rem',
    color: HueNeutral700,
    '&.selected': {
      backgroundColor: HueBlue50,
      borderColor: HueBlue700,
      color: HueBlue700,
    },
    '&:hover:not(.selected)': {
      backgroundColor: HueNeutral200,
    },
  } as SxProps<Theme>,
  textarea: {
    width: '100%',
    borderRadius: BorderRadiusMain,
    border: `1px solid ${HueNeutral200}`,
    padding: Spacing2,
    fontSize: '0.875rem',
    fontFamily: 'inherit',
    resize: 'vertical',
    minHeight: '72px',
    boxSizing: 'border-box',
    '&:focus': {
      outline: `2px solid ${HueBlue700}`,
      borderColor: 'transparent',
    },
  } as SxProps<Theme>,
};

// Keyframe animations + hover classes for the thumb buttons.
// color/opacity intentionally omitted from buttonStyles.thumb so these
// CSS classes can control them without competing with inline specificity.
export const thumbAnimationCss = `
  @keyframes fb-option-in {
    from { opacity: 0; }
    to   { opacity: 1; }
  }
  .fb-option {
    opacity: 0;
    animation: fb-option-in 0.3s ease both;
  }
  .fb-option:not(:disabled):hover {
    transform: translateX(3px);
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.07);
  }
  .fb-option:not(:disabled):active {
    transform: scale(0.975);
    transition-duration: 0.07s !important;
    box-shadow: none;
  }
  .fb-thumb-up {
    background: none;
    color: ${HueNeutral500};
    opacity: 0.6;
    transition: color 0.15s ease, opacity 0.15s ease, background-color 0.15s ease;
  }
  .fb-thumb-down {
    background: none;
    color: ${HueNeutral500};
    opacity: 0.6;
    transition: color 0.15s ease, opacity 0.15s ease, background-color 0.15s ease;
  }
  .fb-thumb-up:hover:not(:disabled) {
    color: ${HueBlue700};
    opacity: 1;
    background-color: ${HueNeutral200};
  }
  .fb-thumb-down:hover:not(:disabled) {
    color: ${HueBlue700};
    opacity: 1;
    background-color: ${HueNeutral200};
  }
  .fb-copy {
    background: none;
    color: ${HueNeutral500};
    opacity: 0.6;
    transition: color 0.15s ease, opacity 0.15s ease, background-color 0.15s ease;
  }
  .fb-copy:hover:not(:disabled) {
    color: ${HueBlue700};
    opacity: 1;
    background-color: ${HueNeutral200};
  }
`;

// Plain CSS objects for native <button> and <textarea> elements
export const buttonStyles: Record<string, React.CSSProperties> = {
  thumb: {
    border: 'none',
    cursor: 'pointer',
    padding: '6px',
    borderRadius: '50%',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    // background, color, and opacity are intentionally absent — thumbAnimationCss
    // classes own these so :hover can override them without !important.
  },
  thumbSelected: {
    color: HueBlue700,
    opacity: 1,
    backgroundColor: HueBlue50,
    border: `1px solid ${HueBlue700}`,
  },
  option: {
    padding: '14px 18px',
    borderRadius: '10px',
    border: `1px solid ${HueNeutral200}`,
    backgroundColor: 'white',
    cursor: 'pointer',
    textAlign: 'left',
    fontSize: '0.9375rem',
    fontWeight: 500,
    color: '#1a1a1a',
    width: '100%',
    transition:
      'transform 0.2s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.18s ease, border-color 0.15s ease, background-color 0.15s ease',
  },
  optionSelected: {
    backgroundColor: 'white',
    border: `1.5px solid ${HueBlue700}`,
    color: HueBlue700,
    fontWeight: 400,
  },
  textarea: {
    width: '100%',
    borderRadius: '10px',
    border: `1px solid ${HueNeutral200}`,
    padding: '12px 14px',
    fontSize: '0.9375rem',
    fontFamily: 'inherit',
    resize: 'vertical',
    minHeight: '80px',
    boxSizing: 'border-box' as const,
    backgroundColor: '#f8f9fa',
    color: HueNeutral500,
  },
  sendButton: {
    alignSelf: 'flex-end',
    padding: `${Spacing2} ${Spacing4}`,
    backgroundColor: HueBlue700,
    color: 'white',
    border: 'none',
    borderRadius: BorderRadiusMain,
    cursor: 'pointer',
    fontSize: '0.875rem',
    fontWeight: 600,
  },
  sendButtonDisabled: {
    backgroundColor: HueNeutral200,
    color: HueNeutral500,
    cursor: 'not-allowed',
  },
};
