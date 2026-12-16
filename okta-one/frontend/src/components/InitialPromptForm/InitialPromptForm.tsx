'use client';

import { FC, useRef } from 'react';
import { styles } from './InitialPromptForm.styles';
import { Box, Button, Heading1, Paragraph } from '@okta/odyssey-react-mui';
import { keyframes } from '@mui/material/styles';
import { UserInput } from '../UserInput/UserInput';
import { DexLogo } from '../DexLogo';

const fadeInUp = keyframes({
  from: { opacity: 0, transform: 'translateY(18px)' },
  to: { opacity: 1, transform: 'translateY(0)' },
});

const getGreeting = (name?: string): string => {
  const hour = new Date().getHours();
  const timeOfDay = hour < 12 ? 'morning' : hour < 17 ? 'afternoon' : 'evening';
  const firstName = name?.split(' ')[0];
  return firstName ? `Good ${timeOfDay}, ${firstName}` : `Good ${timeOfDay}`;
};

export namespace InitialPromptForm {
  export interface Props {
    onSubmit: PromptHandler;
    disabled?: boolean;
    userName?: string;
    greeting?: string;
    dexVariant?: DexLogo.Props['variant'];
  }
}

const SUGGESTIONS = [
  'What are my options for live IT support?',
  'What is the Okta Voice survey?',
  'Help with 2027 Open Enrollment',
];

export const InitialPromptForm: FC<InitialPromptForm.Props> = ({
  onSubmit,
  disabled,
  userName,
  greeting,
  dexVariant,
}) => {
  const inputRef = useRef<UserInput.Handle>(null);

  return (
    <Box sx={styles.root}>
      <Box sx={{ animation: `${fadeInUp} 0.5s ease-out both`, width: '100%' }}>
        <Box sx={styles.header}>
          <DexLogo size={80} isAnimated variant={dexVariant} />
          <Box sx={styles.headerText}>
            <Heading1>{greeting ?? getGreeting(userName)}</Heading1>
            <Paragraph color="textSecondary">
              <strong>I&apos;m Dex. Ready when you are!</strong>
            </Paragraph>
          </Box>
        </Box>
      </Box>
      <Box
        sx={{
          animation: `${fadeInUp} 0.5s ease-out 0.15s both`,
          width: '100%',
        }}
      >
        <UserInput
          ref={inputRef}
          placeholder="Ask anything across IT, People, Travel, Expense…"
          disabled={disabled}
          onSubmit={onSubmit}
        />
      </Box>
      <Box
        sx={{
          animation: `${fadeInUp} 0.5s ease-out 0.3s both`,
          width: '100%',
        }}
      >
        <Box sx={styles.suggestions}>
          {SUGGESTIONS.map((text) => (
            <Button
              key={text}
              label={text}
              variant="secondary"
              onClick={() => inputRef.current?.submit(text)}
            />
          ))}
        </Box>
      </Box>
    </Box>
  );
};
