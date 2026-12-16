import { SxProps, Theme } from '@mui/material';
import { Spacing3, Spacing8 } from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: 'flex',
    flexDirection: 'column',
    gap: Spacing3,
    flex: 1,
    paddingBlockStart: Spacing8,
    // Deliberately no `overflowY: auto` here — this component is only ever
    // rendered inside Chat.tsx's already-scrolling container, so declaring
    // a second one here would just be a redundant, dead scroll context.
  },
};
