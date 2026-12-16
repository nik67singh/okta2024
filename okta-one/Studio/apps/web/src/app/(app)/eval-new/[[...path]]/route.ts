import { notFound } from "next/navigation";
import {
  redirectEvalPage,
  type EvalPageSearchParams,
} from "@/features/eval-new/shared/redirectEvalPage";

export async function GET(
  request: Request,
  {
    params,
  }: {
    params: Promise<{ path?: string[] }>;
  },
) {
  const { path = [] } = await params;
  const query: EvalPageSearchParams = Object.create(null);
  const search = new URL(request.url).searchParams;
  for (const key of new Set(search.keys())) {
    const values = search.getAll(key);
    query[key] = values.length === 1 ? values[0] : values;
  }
  const [section, id, detail] = path;

  if (!path.length) {
    const { tab, ...rest } = query;
    return redirectEvalPage(
      tab === "dataset-experiments" ? "/datasets" : "/play",
      rest,
    );
  }
  if (section === "play" && path.length === 1) {
    return redirectEvalPage("/play", query);
  }
  if (section === "dataset-experiments") {
    if (path.length === 1) return redirectEvalPage("/datasets", query);
    if (
      path.length === 2 ||
      (path.length === 3 &&
        (detail === "experiments" || detail === "questions"))
    ) {
      return redirectEvalPage(
        `/datasets/${encodeURIComponent(id)}/${detail ?? "experiments"}`,
        query,
      );
    }
  }
  if (section === "experiments") {
    if (path.length === 2) {
      return redirectEvalPage(
        id === "new"
          ? "/datasets/experiments/new"
          : `/datasets/experiments/runs/${encodeURIComponent(id)}`,
        query,
      );
    }
    if (id === "sessions" && path.length === 3) {
      const { datasetId, ...rest } = query;
      const destination =
        typeof datasetId === "string" && datasetId
          ? `/datasets/${encodeURIComponent(datasetId)}/experiments/${encodeURIComponent(detail)}`
          : `/datasets/experiments/sessions/${encodeURIComponent(detail)}`;
      return redirectEvalPage(destination, rest);
    }
  }
  if (
    section === "template-preview" &&
    id === "experiment" &&
    process.env.NODE_ENV === "development"
  ) {
    if (
      path.length === 2 ||
      (path.length === 3 &&
        (detail === "eval-diagnostics" || detail === "question-results"))
    ) {
      return redirectEvalPage(
        `/datasets/template-preview/experiment/${detail ?? "eval-diagnostics"}`,
        query,
      );
    }
  }
  notFound();
}
