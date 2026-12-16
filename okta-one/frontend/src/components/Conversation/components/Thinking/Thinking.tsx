import { FC } from 'react';
import { Box, Typography } from '@okta/odyssey-react-mui';
import { styles } from './Thinking.styles';
import { DexLogo } from '@/components/DexLogo';

namespace Thinking {
  export interface Props {
    label?: string;
  }
}

export const Thinking: FC<Thinking.Props> = ({ label = 'Thinking...' }) => (
  <Box sx={styles.root}>
    <DexLogo size={32} isAnimated />
    <Typography>{label}</Typography>
  </Box>
);
