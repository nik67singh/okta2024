import { CSSProperties } from 'react';
import {
  Spacing2,
  Spacing4,
  BorderColorDisplay,
  BorderRadiusMain,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, CSSProperties> = {
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))',
    gap: Spacing4,
    margin: `${Spacing4} 0`,
  },
  card: {
    display: 'flex',
    flexDirection: 'column',
    borderRadius: BorderRadiusMain,
    border: `1px solid ${BorderColorDisplay}`,
    overflow: 'hidden',
  },
  cardBody: {
    display: 'flex',
    flexDirection: 'column',
    flex: 1,
    gap: Spacing2,
    padding: Spacing4,
  },
  title: {
    margin: 0,
    fontWeight: 600,
  },
  tokenList: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-start',
    gap: Spacing2,
  },
  role: {
    margin: 0,
    fontSize: '0.9em',
  },
  usedBy: {
    margin: 0,
    fontSize: '0.8em',
    opacity: 0.7,
  },
};

export const getSwatchBarStyle = (hex: string): CSSProperties => ({
  height: '12px',
  backgroundColor: hex,
});
