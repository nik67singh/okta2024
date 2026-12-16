import { SessionExperimentDetail } from "@/features/eval-new/experiment-detail/SessionExperimentDetail";
import {
  redirectEvalPage,
  type EvalPageSearchParams,
} from "@/features/eval-new/shared/redirectEvalPage";

export default async function SessionPage({
  params,
  searchParams,
}: {
  params: Promise<{ sessionId: string }>;
  searchParams: Promise<EvalPageSearchParams>;
}) {
  const { sessionId } = await params;
  const query = await searchParams;
  const { datasetId, ...rest } = query;
  if (typeof datasetId === "string" && datasetId) {
    redirectEvalPage(
      `/datasets/${encodeURIComponent(datasetId)}/experiments/${encodeURIComponent(sessionId)}`,
      rest,
    );
  }
  return (
    <SessionExperimentDetail
      sessionId={sessionId}
      name={typeof query.name === "string" ? query.name : undefined}
    />
  );
}
