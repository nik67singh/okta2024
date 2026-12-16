import { FC, ReactNode } from 'react';
import { Box, Paragraph } from '@okta/odyssey-react-mui';
import { styles } from './Prompt.styles';
import { MarkdownRenderer } from '../Response/MarkdownRenderer';

export namespace Prompt {
  export interface Props {
    children: ReactNode;
  }
}

export const Prompt: FC<Prompt.Props> = ({ children }) => {
  return (
    <Box sx={styles.root}>
      {typeof children === 'string' ? (
        <MarkdownRenderer>{children}</MarkdownRenderer>
      ) : (
        <Paragraph>{children}</Paragraph>
      )}
    </Box>
  );
};
