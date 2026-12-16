"use client";

import { useState } from "react";
import { Loader2 } from "lucide-react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { useEvalRuns } from "./use-eval-runs";
import { EvalScorePanel, type ResultsFilterState } from "./eval-score-panel";
import { EvalDiagnosticsPanel } from "./eval-diagnostics-panel";
import { EvalResultsPanel } from "./eval-results-panel";

type Experiment = { id: string; name: string };

export type EvalPerRunViewProps = {
  selectedExperiments: string[];
  experiments: Experiment[];
};

export function EvalPerRunView({
  selectedExperiments,
  experiments,
}: EvalPerRunViewProps) {
  const { runs, loading, error } = useEvalRuns(
    selectedExperiments,
    experiments,
  );
  const [activeTab, setActiveTab] = useState<
    "score" | "diagnostics" | "results"
  >("score");
  const [resultsFilter, setResultsFilter] = useState<ResultsFilterState>({});

  const effectiveRuns = runs ?? [];

  const jumpToResults = (filter: Partial<ResultsFilterState>) => {
    setResultsFilter((prev) => ({ ...prev, ...filter }));
    setActiveTab("results");
  };

  if (selectedExperiments.length === 0) {
    return (
      <div className="text-muted-foreground rounded-lg border bg-white p-8 text-center text-sm">
        Select one or more experiments to view per-run details.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="text-muted-foreground flex items-center justify-center gap-2 rounded-lg border bg-white p-8 text-sm">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading run details…
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-8 text-center text-sm text-red-700">
        Failed to load run details: {error}
      </div>
    );
  }

  if (!runs || runs.length === 0) {
    return (
      <div className="text-muted-foreground rounded-lg border bg-white p-8 text-center text-sm">
        No run data available for the selected experiment(s).
      </div>
    );
  }

  return (
    <Tabs
      value={activeTab}
      onValueChange={(v) => setActiveTab(v as typeof activeTab)}
    >
      <TabsList>
        <TabsTrigger value="score">Score</TabsTrigger>
        <TabsTrigger value="diagnostics">Diagnostics</TabsTrigger>
        <TabsTrigger value="results">
          Results ({effectiveRuns.length})
        </TabsTrigger>
      </TabsList>
      <TabsContent value="score">
        <EvalScorePanel
          runs={effectiveRuns}
          onJumpToResults={jumpToResults}
        />
      </TabsContent>
      <TabsContent value="diagnostics">
        <EvalDiagnosticsPanel
          runs={effectiveRuns}
          onJumpToResults={jumpToResults}
        />
      </TabsContent>
      <TabsContent value="results">
        <EvalResultsPanel
          runs={effectiveRuns}
          filter={resultsFilter}
          onFilterChange={setResultsFilter}
        />
      </TabsContent>
    </Tabs>
  );
}
