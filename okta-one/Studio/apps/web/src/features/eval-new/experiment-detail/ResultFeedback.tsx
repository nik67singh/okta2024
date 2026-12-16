import {
  Box,
  Button,
  CircularProgress,
  Paragraph,
} from "@okta/odyssey-react-mui";
import { DismissibleCallout } from "@/components/common/feedback";
import { resultText as t } from "./translations";

export function ResultLoading({ label }: { label: string }) {
  return (
    <Box role="status">
      <CircularProgress ariaLabel={label} />
    </Box>
  );
}
export function ResultError({
  label,
  retry,
  busy,
}: {
  label: string;
  retry: () => void;
  busy: boolean;
}) {
  return (
    <DismissibleCallout
      severity="error"
      role="alert"
    >
      <Paragraph>{label}</Paragraph>
      <Button
        label={t("retry")}
        variant="secondary"
        onClick={retry}
        isDisabled={busy}
      />
    </DismissibleCallout>
  );
}
