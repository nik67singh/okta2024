import { ConversationMaxWidth } from '@/tokens';
import { SxProps, Theme } from '@mui/material';
import {
  Spacing3,
  TypographySizeHeading5,
  TypographyLineHeightHeading5,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    width: '100%',
    height: '100%',
    overflowY: 'auto',
    // PageTemplate's `title` always renders as Heading4 with no prop to
    // override it — Figma specs this page's title on the Heading5 token
    // (18px), so beat MUI's h4 class here rather than fork PageTemplate.
    '& h4': {
      textAlign: 'left',
      fontSize: `${TypographySizeHeading5} !important`,
      lineHeight: `${TypographyLineHeightHeading5} !important`,
    },
  },
  inner: {
    width: '100%',
    maxWidth: ConversationMaxWidth,
    margin: '0 auto',
  },
  header: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  rowList: {
    display: 'flex',
    flexDirection: 'column',
    gap: Spacing3,
  },
};
