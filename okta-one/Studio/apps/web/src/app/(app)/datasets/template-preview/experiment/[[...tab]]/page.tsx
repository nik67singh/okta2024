import { notFound, redirect } from "next/navigation";
import { ExperimentDetailPreview } from "@/features/eval-new/detail-preview/ExperimentDetailPreview";

export default async function PreviewPage({
  params,
  searchParams,
}: {
  params: Promise<{ tab?: string[] }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  if (process.env.NODE_ENV !== "development") notFound();
  const { tab } = await params;
  if (!tab?.length) {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(await searchParams)) {
      for (const item of Array.isArray(value)
        ? value
        : value === undefined
          ? []
          : [value])
        query.append(key, item);
    }
    const queryString = query.toString();
    redirect(
      `/datasets/template-preview/experiment/eval-diagnostics${queryString ? `?${queryString}` : ""}`,
    );
  }
  if (
    tab.length !== 1 ||
    !["eval-diagnostics", "question-results"].includes(tab[0])
  )
    notFound();
  return <ExperimentDetailPreview />;
}
