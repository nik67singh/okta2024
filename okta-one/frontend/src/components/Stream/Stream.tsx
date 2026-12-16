'use client';

import { FC } from 'react';
import { styles } from './Stream.styles';
import { Box } from '@okta/odyssey-react-mui';
import ReactMarkdown from 'react-markdown';

export namespace Stream {
  export interface Props {
    textArray: string[];
    isStreaming: boolean;
    isDone: boolean;
  }
}

export const Stream: FC<Stream.Props> = ({ textArray, isDone }) => {
  const sx = { ...styles.root, ...(!isDone ? styles.isStreaming : {}) };
  return (
    <Box sx={sx}>
      <ReactMarkdown>{textArray.join('')}</ReactMarkdown>
    </Box>
  );
};
