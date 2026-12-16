import { UserPromptForm } from '@/components/UserPromptForm/UserPromptForm';
import { Banner, Box, Typography } from '@okta/odyssey-react-mui';
import { styles, visuallyHidden } from './ChatView.styles';
import { FC } from 'react';
import { Conversation, OrbitLoader } from '@/components';

export namespace ChatView {
  export interface Props {
    headingText: string;
    isLoadingThread: boolean;
    displayThread: Thread | null;
    hasErrorLoadingThread: boolean;
    isThinking: boolean;
    thinkingLabel: string;
    animatingId?: string;
    isStreaming: boolean;
    isInputDisabled: boolean;
    onHitlDecision: (decision: string, displayText?: string) => void;
    onHitlFormSubmit: (
      values: Record<string, string>,
      displayText: string,
      actionValue?: string
    ) => void;
    onFeedbackSubmit: Conversation.OnFeedbackSubmit;
    onSubmitPrompt: PromptHandler;
  }
}

export const ChatView: FC<ChatView.Props> = ({
  headingText,
  isLoadingThread,
  displayThread,
  hasErrorLoadingThread,
  isThinking,
  thinkingLabel,
  animatingId,
  isStreaming,
  isInputDisabled,
  onHitlDecision,
  onHitlFormSubmit,
  onFeedbackSubmit,
  onSubmitPrompt,
}) => {
  const shouldShowConversation = Boolean(displayThread);

  return (
    <>
      <Box component="h1" sx={visuallyHidden}>
        {headingText}
      </Box>
      <Box sx={styles.root}>
        {isLoadingThread && !shouldShowConversation && (
          <Box role="status" sx={styles.loadingState}>
            <OrbitLoader />
            <Typography>Loading conversation...</Typography>
          </Box>
        )}
        {shouldShowConversation && displayThread && (
          <Conversation
            thread={displayThread}
            isThinking={isThinking}
            thinkingLabel={thinkingLabel}
            animatingId={animatingId}
            isStreaming={isStreaming}
            onHitlDecision={onHitlDecision}
            onHitlFormSubmit={onHitlFormSubmit}
            onFeedbackSubmit={onFeedbackSubmit}
          />
        )}
        {hasErrorLoadingThread && (
          <Box sx={styles.errorState}>
            <Banner severity="error" text="Couldn't load this conversation." />
          </Box>
        )}
      </Box>
      <Box sx={styles.form}>
        <UserPromptForm onSubmit={onSubmitPrompt} disabled={isInputDisabled} />
      </Box>
    </>
  );
};
