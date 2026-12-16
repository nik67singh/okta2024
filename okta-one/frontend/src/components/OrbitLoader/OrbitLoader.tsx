import { FC } from 'react';
import { Box } from '@okta/odyssey-react-mui';
import { styles } from './OrbitLoader.styles';

export namespace OrbitLoader {
  export interface Props {
    size?: 'sm' | 'lg';
  }
}

export const OrbitLoader: FC<OrbitLoader.Props> = ({ size = 'sm' }) => (
  <Box
    aria-hidden={true}
    sx={size === 'lg' ? styles.containerLg : styles.container}
  >
    <Box component="span" sx={styles.dot1} />
    <Box component="span" sx={styles.dot2} />
    <Box component="span" sx={styles.dot3} />
  </Box>
);
