import { Box, Button, Heading5 } from "@okta/odyssey-react-mui";
import { EditIcon } from "@okta/odyssey-react-mui/icons";
import { reviewAndSubmitStepStyles as styles } from "./index.styles";

type ReviewSectionHeadingProps = {
  title: string;
  editLabel: string;
  onEdit: () => void;
};

export function ReviewSectionHeading({
  title,
  editLabel,
  onEdit,
}: ReviewSectionHeadingProps) {
  return (
    <Box sx={styles.sectionHeading}>
      <Heading5>{title}</Heading5>
      <Button
        ariaLabel={editLabel}
        label=""
        onClick={onEdit}
        size="small"
        startIcon={<EditIcon />}
        tooltipText={editLabel}
        variant="floating"
      />
    </Box>
  );
}
