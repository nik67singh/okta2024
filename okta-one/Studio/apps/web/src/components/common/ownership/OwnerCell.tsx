import { Box } from "@okta/odyssey-react-mui";
import { PlainTextTooltip } from "@/components/common/listing";
import { translate } from "@/locales/translator";
import { ownerCellStyles } from "./OwnerCell.styles";

// Shared owner cell: the primary owner's name, then an action-coloured "+N" for
// the other owners, with a tooltip listing all of them. The "+N" copy is shared
// so every feature shows the same text.
export function OwnerCell({
  ownerName,
  ownerNames,
}: {
  ownerName: string;
  ownerNames: string[];
}) {
  const additionalCount = ownerNames.length - 1;
  if (additionalCount <= 0) return <>{ownerName}</>;

  return (
    <PlainTextTooltip text={ownerNames.join(", ")}>
      {ownerName}{" "}
      <Box
        component="span"
        sx={ownerCellStyles.additionalOwners}
      >
        {translate("studio.common.owners.additional", {
          count: additionalCount,
        })}
      </Box>
    </PlainTextTooltip>
  );
}
