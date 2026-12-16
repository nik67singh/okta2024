import { ConversationMaxWidth } from '@/tokens';
import { SxProps, Theme } from '@mui/material';
import {
  BorderRadiusTight,
  BorderRadiusOuter,
  Spacing2,
  Spacing3,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: 'grid',
    justifyItems: 'center',
    maxWidth: ConversationMaxWidth,
    margin: '0 auto',
    width: '100%',
    gap: Spacing3,
    '> div[role="alert"]': {
      width: '100%',
      borderRadius: BorderRadiusTight,
    },
  },
  header: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: Spacing3,
  },
  headerText: {
    display: 'flex',
    flexDirection: 'column',
    textAlign: 'left',
  },
  suggestions: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: Spacing2,
    justifyContent: 'center',
    width: '100%',
    '> button': {
      borderRadius: `${BorderRadiusOuter} !important`,
      paddingInline: `${Spacing3} !important`,
    },
  },
};
