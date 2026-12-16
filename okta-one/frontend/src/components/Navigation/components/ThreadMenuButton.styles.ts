import { CSSProperties } from 'react';
import {
  BorderRadiusMain,
  HueNeutral200,
  HueNeutral500,
  HueNeutral700,
  Spacing2,
  Spacing3,
} from '@okta/odyssey-design-tokens';

export const styles = {
  // Non-interactive placeholder that keeps the nav item's end-icon space
  // reserved and provides coordinates for the portaled button.
  wrapper: {
    display: 'inline-flex',
    width: '28px',
    height: '28px',
  } as CSSProperties,
  menuButton: (
    isMenuOpen: boolean,
    shown: boolean,
    rect?: DOMRect | null
  ): CSSProperties => ({
    ...(rect
      ? {
          position: 'fixed',
          top: rect.top,
          left: rect.left,
          width: rect.width,
          height: rect.height,
        }
      : { position: 'relative' }),
    background: isMenuOpen ? HueNeutral200 : 'none',
    border: 'none',
    cursor: 'pointer',
    padding: '2px',
    borderRadius: '4px',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    color: shown ? HueNeutral700 : HueNeutral500,
    opacity: shown ? 1 : 0,
    pointerEvents: shown ? 'auto' : 'none',
    zIndex: 1000,
  }),
  menu: {
    position: 'fixed',
    backgroundColor: 'white',
    borderRadius: BorderRadiusMain,
    border: `1px solid ${HueNeutral200}`,
    boxShadow: '0 4px 16px rgba(0,0,0,0.12)',
    zIndex: 2000,
    minWidth: '160px',
    padding: '4px 0',
  } as CSSProperties,
  deleteButton: {
    width: '100%',
    background: 'none',
    border: 'none',
    cursor: 'pointer',
    padding: `${Spacing2} ${Spacing3}`,
    display: 'flex',
    alignItems: 'center',
    gap: Spacing2,
    fontSize: '0.875rem',
    color: HueNeutral700,
    textAlign: 'left',
  } as CSSProperties,
};
