import { RouteLoadingSkeleton } from "@/components/common/feedback/organisms/RouteLoadingSkeleton";
import { appRouteTranslations } from "../translations";

export default function Loading() {
  return (
    <RouteLoadingSkeleton
      label={appRouteTranslations.loading.observability()}
    />
  );
}
