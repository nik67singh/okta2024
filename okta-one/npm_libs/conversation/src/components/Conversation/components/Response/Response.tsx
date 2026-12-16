'use client';

import { FC, ReactNode } from 'react';
import { Box } from '@okta/odyssey-react-mui';
import { keyframes } from '@mui/material/styles';
import { styles } from './Response.styles';
import { MarkdownRenderer } from './MarkdownRenderer';

const fadeInUp = keyframes({
  from: { opacity: 0, transform: 'translateY(10px)' },
  to: { opacity: 1, transform: 'translateY(0)' },
});

const listItemPattern = /^\s*(?:[-+*]|\d+[.)])\s+/;

function splitResponseBlocks(content: string): string[] {
  return content
    .split('\n\n')
    .filter(Boolean)
    .reduce<string[]>((blocks, block) => {
      const previousBlock = blocks.at(-1);
      // Responses are split into blocks for staggered animation, but a blank
      // line can also separate items in one Markdown list. Keep adjacent list
      // blocks together so the renderer preserves the list's numbering.
      if (
        previousBlock &&
        listItemPattern.test(previousBlock) &&
        listItemPattern.test(block)
      ) {
        blocks[blocks.length - 1] = `${previousBlock}\n\n${block}`;
      } else {
        blocks.push(block);
      }

      return blocks;
    }, []);
}

export namespace Response {
  export interface Props {
    children: ReactNode;
    animate?: boolean;
  }
}

export const Response: FC<Response.Props> = ({ children, animate }) => {
  const blocks = splitResponseBlocks(String(children));

  return (
    <Box sx={styles.root}>
      {blocks.map((block, i) => (
        <Box
          key={i}
          sx={{
            ...styles.block,
            ...(animate && {
              animation: `${fadeInUp} 0.4s ease both`,
              animationDelay: `${i * 0.07}s`,
            }),
          }}
        >
          <MarkdownRenderer>{block}</MarkdownRenderer>
        </Box>
      ))}
    </Box>
  );
};
