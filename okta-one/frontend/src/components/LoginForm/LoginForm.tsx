'use client';

import { FC, useState } from 'react';
import { styles, imageStyles, visuallyHidden } from './LoginForm.styles';
import { Box, Button, Paragraph } from '@okta/odyssey-react-mui';
import { OrbitLoader } from '../OrbitLoader';
import { LoginError } from '../LoginError';
import Image from 'next/image';

export namespace LoginForm {
  export interface Props {
    loginHandler: () => void;
    error?: string | null;
  }
}

export const LoginForm: FC<LoginForm.Props> = ({ loginHandler, error }) => {
  const [isLoggingIn, setIsLoggingIn] = useState(false);

  const onLoginButtonClick = () => {
    setIsLoggingIn(true);
    loginHandler();
  };

  return (
    <Box component="main" sx={styles.root}>
      <Box component="h1" sx={visuallyHidden}>
        Okta One
      </Box>
      <Image
        src="/okta-one-text-logo.svg"
        alt="Okta One"
        width={310}
        height={93}
        style={imageStyles.logo}
      />
      <Paragraph color="textSecondary">
        Your digital co-workers, all in one place
      </Paragraph>
      <Image
        src="/login-dex.svg"
        width={463}
        height={439}
        alt=""
        style={imageStyles.dex}
      />
      {isLoggingIn ? (
        <Box sx={styles.loginLoader}>
          <OrbitLoader />
        </Box>
      ) : (
        <Button
          label="Continue with Okta"
          onClick={onLoginButtonClick}
          variant="secondary"
        />
      )}
      {error && !isLoggingIn && <LoginError error={error} />}
    </Box>
  );
};
