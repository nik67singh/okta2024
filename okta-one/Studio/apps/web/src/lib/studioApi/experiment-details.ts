import { evalExperimentDetailedResultsApiEvalExperimentsSessionIdDetailedResultsGet as getDetails } from "@/lib/generated/studio/eval/eval";
import { parseExperimentDetails } from "./eval-datasets";

/** Load one complete result set so local filtering/export never uses only page one. */
export async function fetchAllExperimentDetails(
  sessionId: string,
  signal?: AbortSignal,
) {
  const fetchPage = async (offset: number) => {
    if (signal?.aborted)
      throw new DOMException("Request aborted", "AbortError");
    const response = await getDetails(
      sessionId,
      { limit: 500, offset },
      { signal },
    );
    return parseExperimentDetails(response.data);
  };
  const first = await fetchPage(0);
  const runs = [...first.runs];
  const seen = new Set(runs.map((row) => row.run_id).filter(Boolean));
  while (runs.length < first.total_runs) {
    const page = await fetchPage(runs.length);
    if (!page.runs.length || page.session_id !== first.session_id) {
      throw new Error("Incomplete experiment results response");
    }
    for (const row of page.runs) {
      if (row.run_id && seen.has(row.run_id)) {
        throw new Error("Repeated experiment results page");
      }
      if (row.run_id) seen.add(row.run_id);
    }
    runs.push(...page.runs);
  }
  if (signal?.aborted) throw new DOMException("Request aborted", "AbortError");
  return { ...first, runs };
}
