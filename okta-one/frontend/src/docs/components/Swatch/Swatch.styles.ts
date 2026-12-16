import { CSSProperties } from 'react';
import {
  BorderColorDisplay,
  BorderRadiusMain,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, CSSProperties> = {
  wrapper: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '0.5em',
    fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
    whiteSpace: 'nowrap',
  },
};

export const getSwatchChipStyle = (hex: string): CSSProperties => ({
  display: 'inline-block',
  width: '1.1em',
  height: '1.1em',
  borderRadius: BorderRadiusMain,
  border: `1px solid ${BorderColorDisplay}`,
  backgroundColor: hex,
  flexShrink: 0,
});
