import { ConversationMaxWidth } from '@/tokens';
import { SxProps, Theme } from '@mui/material';
import { HueBlue500, Spacing3, Spacing4 } from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: 'flex',
    flexDirection: 'column',
    flexGrow: 1,
    padding: Spacing4,
    position: 'relative',
    background: `radial-gradient(ellipse at center, ${HueBlue500}10 0%, ${HueBlue500}00 70%)`,
  },
  formWrapper: {
    display: 'flex',
    flexGrow: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  legalFooter: {
    textAlign: 'center',
    paddingBottom: Spacing4,
  },
  chatRoot: {
    display: 'flex',
    flexGrow: 1,
    alignItems: 'stretch',
    justifyContent: 'flex-start',
    paddingInline: Spacing3,
    overflowY: 'auto',
    scrollbarWidth: 'none',
    msOverflowStyle: 'none',
    '&::-webkit-scrollbar': { width: 0, height: 0, display: 'none' },
    '&::-webkit-scrollbar-track': { display: 'none' },
    '&::-webkit-scrollbar-thumb': { display: 'none' },
    '> div': {
      maxWidth: ConversationMaxWidth,
      margin: '0 auto',
      width: '100%',
    },
  },
};
