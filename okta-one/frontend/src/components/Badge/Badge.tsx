import { FC } from 'react';
import { Box } from '@okta/odyssey-react-mui';
import { styles } from './Badge.styles';

export namespace Badge {
  export interface Props {
    text: string;
  }
}

/**
 * Small pill label (e.g. "New"). Sized relative to the surrounding font
 * size, so it scales with whatever text it sits next to.
 */
export const Badge: FC<Badge.Props> = ({ text }) => (
  <Box component="span" sx={styles.badge}>
    {text}
  </Box>
);
