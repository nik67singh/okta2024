import { Button } from "@okta/odyssey-react-mui";

import type { DetailsDrawerAction } from "../types";

export function DetailsDrawerActionButton({
  action,
  fallbackVariant,
}: {
  action: DetailsDrawerAction | undefined;
  fallbackVariant: DetailsDrawerAction["variant"];
}) {
  if (!action || action.isHidden) return null;

  return (
    <Button
      isDisabled={action.isDisabled}
      label={action.label}
      onClick={action.onClick}
      startIcon={action.startIcon}
      variant={action.variant ?? fallbackVariant ?? "secondary"}
    />
  );
}
