import { FC } from 'react';
import { Box } from '@okta/odyssey-react-mui';
import { Conversation, InitialPromptForm } from '@/components';
import { styles } from './LandingView.styles';
import { LegalFooter } from '@/components/LegalFooter';
import { HalloweenLanding } from './HalloweenLanding';
import type { HolidaySeason } from '@/lib/holidaySeason';

export namespace LandingView {
  export interface Props {
    userName?: string;
    submittedPrompt: string | null;
    onSubmit: PromptHandler;
    variant?: HolidaySeason;
  }
}

export const LandingView: FC<LandingView.Props> = ({
  userName,
  submittedPrompt,
  onSubmit,
  variant = 'default',
}) => {
  const optimisticThread: Thread | null = submittedPrompt
    ? {
        id: 'pending-thread',
        title: '',
        messages: [
          {
            id: 'pending-thread',
            role: 'human',
            content: submittedPrompt,
            timestamp: new Date().toISOString(),
          },
        ],
      }
    : null;

  return (
    <Box sx={optimisticThread ? styles.chatRoot : styles.root}>
      {optimisticThread ? (
        <Conversation
          thread={optimisticThread}
          isThinking
          thinkingLabel="Thinking..."
          onFeedbackSubmit={async () => {}}
        />
      ) : (
        <>
          <Box sx={styles.formWrapper}>
            {variant === 'halloween' ? (
              <HalloweenLanding onSubmit={onSubmit} />
            ) : (
              <InitialPromptForm onSubmit={onSubmit} userName={userName} />
            )}
          </Box>
          <Box component="footer" sx={styles.legalFooter}>
            <LegalFooter />
          </Box>
        </>
      )}
    </Box>
  );
};
