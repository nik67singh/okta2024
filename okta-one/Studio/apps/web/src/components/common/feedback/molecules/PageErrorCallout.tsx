import { Box, Callout } from "@okta/odyssey-react-mui";
import { pageErrorCalloutStyles as styles } from "../PageErrorCallout.styles";

type PageErrorCalloutProps = {
  testId?: string;
  text: string;
  title?: string;
};

// A full-page error shown in place of a page's content, for example when the
// record it edits cannot be loaded. It announces itself as an alert.
export function PageErrorCallout({
  testId,
  text,
  title,
}: PageErrorCalloutProps) {
  return (
    <Box
      data-testid={testId}
      sx={styles.root}
    >
      <Callout
        role="alert"
        severity="error"
        text={text}
        title={title}
      />
    </Box>
  );
}
