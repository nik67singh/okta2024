import { CSSProperties } from 'react';
import { SxProps, Theme } from '@mui/material';
import {
  HueBlue50,
  BorderStyleMain,
  BorderWidthMain,
  BorderColorDisplay,
  BorderRadiusMain,
  Spacing2,
  Spacing3,
  Spacing4,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  bottomSection: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: Spacing2,
    marginBlockStart: 'auto',
  },
  root: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    height: '100vh',
    width: '50px',
    backgroundColor: HueBlue50,
    borderInlineEnd: `${BorderStyleMain} ${BorderWidthMain} ${BorderColorDisplay}`,
    flexShrink: 0,
    paddingBlock: Spacing3,
    gap: Spacing2,
  },
};

export const expandItemStyle: CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  padding: Spacing2,
  borderRadius: BorderRadiusMain,
  cursor: 'pointer',
  border: 'none',
  marginBlockEnd: Spacing4,
};

export const itemStyle: CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  padding: Spacing2,
  borderRadius: BorderRadiusMain,
  cursor: 'pointer',
  border: 'none',
};

export const itemHoverCSS = `
  .collapsed-sidebar-item {
    background-color: transparent;
    cursor: pointer;
  }
  .collapsed-sidebar-item:hover {
    background-color: rgba(0, 0, 0, 0.06);
  }
  .collapsed-sidebar-item svg {
    width: 20px;
    height: 20px;
  }
  .collapsed-sidebar-expand svg {
    width: 16px;
    height: 16px;
  }
  .collapsed-sidebar-new-chat svg {
    width: 26px;
    height: 26px;
  }
`;
