import { EmptyState } from "@okta/odyssey-react-mui";

import { detailsDrawerTranslations } from "../translations";

export function DetailsDrawerEmptyState() {
  return (
    <EmptyState
      description={detailsDrawerTranslations.empty.description()}
      heading={detailsDrawerTranslations.empty.title()}
    />
  );
}
