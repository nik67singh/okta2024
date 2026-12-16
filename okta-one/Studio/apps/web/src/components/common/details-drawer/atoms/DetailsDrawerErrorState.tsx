import { Callout } from "@okta/odyssey-react-mui";

import { detailsDrawerTranslations } from "../translations";
import type { DetailsDrawerState } from "../types";

export function DetailsDrawerErrorState<TData>({
  state,
}: {
  state: DetailsDrawerState<TData>;
}) {
  const message = getErrorMessage(state.error);

  return (
    <Callout
      role="alert"
      severity="error"
      text={message || detailsDrawerTranslations.error.defaultText()}
      title={detailsDrawerTranslations.error.title()}
    />
  );
}

function getErrorMessage(error: unknown) {
  if (error instanceof Error) return error.message;
  if (typeof error === "string") return error;
  return detailsDrawerTranslations.error.defaultText();
}
