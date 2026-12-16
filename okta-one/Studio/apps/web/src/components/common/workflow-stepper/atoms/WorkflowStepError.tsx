import { Box } from "@okta/odyssey-react-mui";
import { DismissibleCallout } from "@/components/common/feedback";
import type { WorkflowStepError as WorkflowStepErrorType } from "../types";
import { workflowStepErrorStyles as styles } from "./WorkflowStepError.styles";

export function WorkflowStepError({
  error,
  onDismiss,
  retryLabel,
  onRetry,
}: {
  error: WorkflowStepErrorType;
  onDismiss: () => void;
  onRetry?: () => void;
  retryLabel: string;
}) {
  return (
    <Box sx={styles.root}>
      <DismissibleCallout
        closeLabel="Dismiss error"
        linkText={onRetry ? retryLabel : undefined}
        onClose={onDismiss}
        onLinkClick={onRetry}
        role="alert"
        severity="error"
        text={error.message}
        title={error.title}
      />
    </Box>
  );
}
