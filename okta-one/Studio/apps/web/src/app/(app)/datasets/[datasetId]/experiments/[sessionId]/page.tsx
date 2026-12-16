import { SessionExperimentDetail } from "@/features/eval-new/experiment-detail/SessionExperimentDetail";

export default async function SessionExperimentPage({
  params,
  searchParams,
}: {
  params: Promise<{ datasetId: string; sessionId: string }>;
  searchParams: Promise<{ name?: string }>;
}) {
  const { datasetId, sessionId } = await params;
  const { name } = await searchParams;
  return (
    <SessionExperimentDetail
      sessionId={sessionId}
      datasetId={datasetId}
      name={name}
    />
  );
}
