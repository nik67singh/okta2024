import { ExperimentRunDetails } from "@/features/eval-new/new-experiment/ExperimentRunDetails";

export default async function ExperimentRunPage({
  params,
  searchParams,
}: {
  params: Promise<{ evalId: string }>;
  searchParams: Promise<{ datasetId?: string }>;
}) {
  const { evalId } = await params;
  const { datasetId } = await searchParams;
  return (
    <ExperimentRunDetails
      evalId={evalId}
      datasetId={datasetId}
    />
  );
}
