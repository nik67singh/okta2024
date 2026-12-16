import { DatasetDetails } from "@/features/eval-new/dataset-experiments/DatasetDetails";
export default async function ExperimentsPage({
  params,
}: {
  params: Promise<{ datasetId: string }>;
}) {
  const { datasetId } = await params;
  return (
    <DatasetDetails
      key={datasetId}
      datasetId={datasetId}
      tab="experiments"
    />
  );
}
