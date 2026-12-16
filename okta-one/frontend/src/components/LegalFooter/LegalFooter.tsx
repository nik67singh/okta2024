import { FC } from 'react';
import { Box, Subordinate } from '@okta/odyssey-react-mui';
import { styles } from './LegalFooter.styles';

export const LegalFooter: FC = () => (
  <Box sx={styles.root}>
    <Subordinate>
      <strong>Okta One is AI-powered.</strong> Generated responses may be
      inaccurate, incomplete, or out of date. You are responsible for verifying
      the output for accuracy.{' '}
      <a
        href="https://docs.google.com/document/d/1LP6RAKEWpXkwUVp-1xRgfjFd7r6eUubCo1KjdDe5nWc"
        target="_blank"
      >
        Learn more
      </a>
      .
    </Subordinate>
  </Box>
);
