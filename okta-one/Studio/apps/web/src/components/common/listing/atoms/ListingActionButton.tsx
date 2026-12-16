import { Button } from "@okta/odyssey-react-mui";

import type { ListingAction } from "../types";

type ListingActionButtonProps = {
  action?: ListingAction;
  fallbackVariant: ListingAction["variant"];
};

export function ListingActionButton({
  action,
  fallbackVariant,
}: ListingActionButtonProps) {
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
