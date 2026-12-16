import { CSSProperties } from 'react';
import { Theme } from '@mui/material';
import { SystemStyleObject } from '@mui/system';
import {
  HueBlue50,
  HueBlue200,
  TypographyColorSubordinate,
  BorderRadiusMain,
  Spacing3,
  TypographyScale0,
  Spacing1,
} from '@okta/odyssey-design-tokens';

export const getFooterNavItemStyle = (isHovered: boolean): CSSProperties => ({
  display: 'flex',
  alignItems: 'center',
  gap: Spacing3,
  width: '100%',
  padding: '12px 16px',
  lineHeight: '1.2',
  background: isHovered ? 'rgba(0, 0, 0, 0.06)' : 'none',
  border: 'none',
  cursor: 'pointer',
  borderRadius: BorderRadiusMain,
  textAlign: 'left',
  fontSize: 'inherit',
  fontFamily: 'inherit',
  color: 'inherit',
});

export const getAccountNavItemStyle = (isHovered: boolean): CSSProperties =>
  getFooterNavItemStyle(isHovered);

export const externalLinkIconStyle: CSSProperties = {
  flexShrink: 0,
};

export const accountNavItemNameStyle: CSSProperties = {
  flex: 1,
  overflow: 'hidden',
  minWidth: 0,
  maxWidth: '161px',
  display: 'flex',
  flexDirection: 'column',
};

export const accountNavItemNameLineStyle: CSSProperties = {
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
};

export const accountNavItemEmailLineStyle: CSSProperties = {
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
  fontSize: TypographyScale0,
  color: TypographyColorSubordinate,
};

export const styles: Record<string, SystemStyleObject<Theme>> = {
  root: {
    height: '100vh',
    backgroundColor: HueBlue50,
    borderInlineEnd: `1px solid ${HueBlue200}`,
    '[data-se="collapsible-region"]': {
      backgroundColor: HueBlue50,
    },
    '[data-se="sidenav-header-logo-container"]': {
      backgroundColor: `${HueBlue50} !important`,
    },
    '[data-se="scrollable-region"]': {
      scrollbarWidth: 'none',
      '&::-webkit-scrollbar': { display: 'none' },
    },
    '[data-se="scrollable-region"] > *:last-child': {
      backgroundColor: `${HueBlue50} !important`,
      padding: '0 !important',
    },
    '> nav [data-se="sidenav-header-logo"]': {
      textDecoration: 'none',
    },
    'button[data-se="sidenav-toggle-button"]': {
      svg: {
        transform: 'rotate(180deg)',
      },
      ':hover': {
        color: 'white',
      },
    },
    'div[data-se="collapsible-region"] > div > div:last-child': {
      backgroundColor: `${HueBlue50} !important`,
    },
    'nav li:hover': {
      backgroundColor: 'rgba(0, 0, 0, 0.06) !important',
    },
    'nav li > div': {
      backgroundColor: 'transparent !important',
    },
    '[data-se="tb--sidenav-text-container"]': {
      paddingBlock: '8.5px !important',
    },
    '[data-se="tb--sidenav-text-container"] > div:last-child': {
      lineHeight: '1.2',
      whiteSpace: 'nowrap',
      overflow: 'hidden',
      textOverflow: 'ellipsis',
      minWidth: 0,
      maxWidth: 'calc(201px - 0.75rem)',
    },
    'li#connect-tools [data-se="tb--sidenav-text-container"] > div:last-child::after':
      {
        content: 'var(--connect-tools-count)',
        color: TypographyColorSubordinate,
        marginInlineStart: Spacing1,
      },
    'li#connect-tools > div': {
      display: 'flex !important',
      alignItems: 'center',
    },
  },
  footer: {
    display: 'flex',
    flexDirection: 'column',
  },
  iconSlot: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
    overflow: 'hidden',
  },
};

export const getConnectToolsCountVar = (
  connectedAppsCount: number,
  totalAppsCount: number
): SystemStyleObject<Theme> => ({
  '--connect-tools-count': `" (${connectedAppsCount}/${totalAppsCount})"`,
});

export const getPendingTitleStyles = (threadId: string): string => `
  li[id="${CSS.escape(threadId)}"] {
    position: relative !important;
    overflow: hidden !important;
  }
  li[id="${CSS.escape(threadId)}"] span {
    color: transparent !important;
  }
  li[id="${CSS.escape(threadId)}"]::after {
    content: '';
    position: absolute;
    top: 8px;
    bottom: 8px;
    left: 38px;
    right: 10px;
    border-radius: 4px;
    pointer-events: none;
    background: linear-gradient(
      90deg,
      rgba(0, 0, 0, 0.05) 0%,
      rgba(0, 0, 0, 0.1) 40%,
      rgba(0, 0, 0, 0.05) 100%
    );
    background-size: 200% 100%;
    animation: pendingTitleShimmer 1.5s infinite linear;
  }
  @keyframes pendingTitleShimmer {
    0% { background-position: 200% 0; }
    100% { background-position: -200% 0; }
  }
`;
