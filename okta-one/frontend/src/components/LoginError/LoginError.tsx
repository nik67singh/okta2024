import { FC } from 'react';
import { styles } from './LoginError.styles';
import { Box, Typography } from '@okta/odyssey-react-mui';

export namespace LoginError {
  export interface Props {
    error: string;
  }
}

const ERROR_MESSAGES: { [key: string]: string } = {
  missing_params:
    'Oops! Something went wrong during login. Please try starting over.',
  server_error:
    "We're having a little trouble on our end. Mind giving it another shot?",
};

const FALLBACK_ERROR_MESSAGE =
  'We hit an unexpected snag. Please try again or contact support if it keeps happening.';

export const LoginError: FC<LoginError.Props> = ({ error }) => (
  <Box sx={styles.root}>
    <Typography color="error">
      {ERROR_MESSAGES[error] || FALLBACK_ERROR_MESSAGE}
    </Typography>
  </Box>
);
