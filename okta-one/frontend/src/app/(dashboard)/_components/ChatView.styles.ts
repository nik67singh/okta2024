import { ConversationMaxWidth } from '@/tokens';
import { SxProps, Theme } from '@mui/material';
import { HueNeutral600, Spacing3 } from '@okta/odyssey-design-tokens';

export const visuallyHidden: SxProps<Theme> = {
  position: 'absolute',
  width: '1px',
  height: '1px',
  padding: 0,
  margin: '-1px',
  overflow: 'hidden',
  clip: 'rect(0, 0, 0, 0)',
  whiteSpace: 'nowrap',
  border: 0,
};

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    flexGrow: 1,
    minHeight: 0,
    overflowY: 'auto',
    display: 'flex',
    flexDirection: 'column',
    paddingInline: 3,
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
  loadingState: {
    maxWidth: ConversationMaxWidth,
    margin: '0 auto',
    width: '100%',
    flexGrow: 1,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: Spacing3,
    color: HueNeutral600,
  },
  errorState: {
    maxWidth: ConversationMaxWidth,
    margin: '0 auto',
    width: '100%',
    flexGrow: 1,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    '& > div[role="alert"]': {
      width: '100%',
    },
  },
  form: {
    flexShrink: 0,
    p: 2,
    borderTop: '1px solid',
    borderColor: 'divider',
  },
};
