import { useCallback, useMemo } from "react";
import {
  Box,
  Button,
  EmptyState,
  Heading4,
  Paragraph,
} from "@okta/odyssey-react-mui";
import { ListingDataViewTable } from "@/components/common/listing/organisms/ListingDataViewTable";
import { InformationCircleIcon } from "@okta/odyssey-react-mui/icons";
import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import { agentPerformance } from "./results-utils";
import {
  diagnosticRows,
  meetsTarget,
  readiness,
  type QuestionSelection,
} from "./diagnostic-model";
import { resultText as t, percent, resultCount } from "./translations";
import { sessionStyles as styles } from "./session.styles";

function Score({
  value,
  metric,
}: {
  value: number | undefined;
  metric: "routing" | "correctness" | "hallucination";
}) {
  if (value == null) return <>{t("missing")}</>;
  const passes = meetsTarget(value, metric);
  return (
    <span
      aria-label={t(passes ? "scoreMeets" : "scoreBelow", {
        score: percent(value),
      })}
    >
      <Box
        component="span"
        sx={passes ? styles.scorePass : styles.scoreFail}
      >
        {percent(value)}
      </Box>
    </span>
  );
}

export function PerformanceTable({
  rows,
  pool,
  onSelect,
}: {
  rows: ExperimentResultRow[];
  pool: string[];
  onSelect?: (selection: QuestionSelection) => void;
}) {
  const agents = useMemo(() => agentPerformance(rows, pool), [rows, pool]);
  const getData = useCallback(() => agents, [agents]);
  const hasUnscoredMetrics = agents.some(
    (agent) =>
      agent.routing == null ||
      agent.correctness == null ||
      agent.hallucination == null,
  );
  return (
    <Box sx={styles.diagnosticBody}>
      <Box sx={styles.diagnosticHint}>
        <Paragraph>{t("targets")}</Paragraph>
      </Box>
      <section aria-label={t("agentPerformance")}>
        <ListingDataViewTable<(typeof agents)[number]>
          getData={getData}
          getRowId={(row) => row.name}
          totalRows={agents.length}
          isEmpty={!agents.length}
          hasSearch={false}
          hasPagination={false}
          emptyPlaceholder={
            <EmptyState
              heading={t("noAgents")}
              description={t("noAgentsDescription")}
            />
          }
          tableLayoutOptions={{
            hasSorting: false,
            hasColumnResizing: true,
            columns: [
              {
                accessorKey: "name",
                header: t("agent"),
                size: 250,
                grow: true,
                Cell: ({ row }) =>
                  onSelect ? (
                    <Box sx={styles.linkButton}>
                      <Button
                        variant="floating"
                        label={row.original.name}
                        ariaLabel={t("inspectAgent", {
                          questions: resultCount(
                            "questions",
                            row.original.questions,
                          ),
                          agent: row.original.name,
                        })}
                        onClick={() => onSelect({ agent: row.original.name })}
                      />
                    </Box>
                  ) : (
                    row.original.name
                  ),
              },
              {
                accessorKey: "questions",
                header: t("questions"),
                size: 110,
                Cell: ({ row }) =>
                  onSelect && row.original.questions > 0 ? (
                    <Box sx={styles.linkButton}>
                      <Button
                        variant="floating"
                        label={String(row.original.questions)}
                        ariaLabel={t("inspectAgent", {
                          questions: resultCount(
                            "questions",
                            row.original.questions,
                          ),
                          agent: row.original.name,
                        })}
                        onClick={() => onSelect({ agent: row.original.name })}
                      />
                    </Box>
                  ) : (
                    row.original.questions
                  ),
              },
              {
                accessorKey: "routing",
                header: t("routingColumn"),
                size: 145,
                Cell: ({ row }) => (
                  <Score
                    value={row.original.routing}
                    metric="routing"
                  />
                ),
              },
              {
                accessorKey: "correctness",
                header: t("correctnessColumn"),
                size: 160,
                Cell: ({ row }) => (
                  <Score
                    value={row.original.correctness}
                    metric="correctness"
                  />
                ),
              },
              {
                accessorKey: "hallucination",
                header: t("hallucination"),
                size: 160,
                Cell: ({ row }) => (
                  <Score
                    value={row.original.hallucination}
                    metric="hallucination"
                  />
                ),
              },
              {
                id: "readiness",
                header: t("readiness"),
                size: 300,
                Cell: ({ row }) => t(readiness(row.original)),
              },
            ],
          }}
        />
      </section>
      {hasUnscoredMetrics && (
        <Box sx={styles.scoringNote}>
          <InformationCircleIcon aria-hidden="true" />
          <Paragraph>{t("notScoredNote")}</Paragraph>
        </Box>
      )}
    </Box>
  );
}

export function FailureTable({
  rows,
  onSelect,
}: {
  rows: ExperimentResultRow[];
  onSelect?: (selection: QuestionSelection) => void;
}) {
  const data = useMemo(() => diagnosticRows(rows), [rows]);
  const groups = useMemo(
    () => [
      { id: "system", rows: data.filter((row) => row.id === "system") },
      {
        id: "routingGroup",
        rows: data.filter((row) =>
          ["wrongAnswer", "noRoute", "wrongRoute"].includes(row.id),
        ),
      },
      {
        id: "qualityGroup",
        rows: data.filter((row) =>
          ["safety", "human", "retrievalGap", "noKnowledge", "claims"].includes(
            row.id,
          ),
        ),
      },
    ],
    [data],
  );
  return (
    <Box sx={styles.diagnosticBody}>
      <section
        aria-label={t("failureModes")}
        style={styles.content}
      >
        {groups.map((group) => (
          <Box
            key={group.id}
            sx={styles.content}
          >
            <Heading4 component="h2">{t("failure." + group.id)}</Heading4>
            <FailureGroupTable
              data={group.rows}
              onSelect={onSelect}
              label={t("failure." + group.id)}
            />
          </Box>
        ))}
      </section>
    </Box>
  );
}

function FailureGroupTable({
  data,
  onSelect,
  label,
}: {
  data: ReturnType<typeof diagnosticRows>;
  label: string;
  onSelect?: (selection: QuestionSelection) => void;
}) {
  const getData = useCallback(() => data, [data]);
  return (
    <section
      aria-label={label}
      style={styles.content}
    >
      <ListingDataViewTable<(typeof data)[number]>
        getData={getData}
        getRowId={(row) => row.id}
        totalRows={data.length}
        hasSearch={false}
        hasPagination={false}
        tableLayoutOptions={{
          hasSorting: false,
          hasColumnResizing: true,
          columns: [
            {
              id: "name",
              header: t("failureModeColumn"),
              size: 300,
              Cell: ({ row }) => t("failure." + row.original.id),
            },
            {
              accessorKey: "count",
              header: t("questions"),
              size: 120,
              Cell: ({ row }) =>
                row.original.count == null ? (
                  t("missing")
                ) : row.original.count > 0 && onSelect ? (
                  <Box sx={styles.linkButton}>
                    <Button
                      variant="floating"
                      label={String(row.original.count)}
                      ariaLabel={t("inspectFailure", {
                        count: row.original.count,
                        mode: t("failure." + row.original.id),
                      })}
                      onClick={() => onSelect({ failure: row.original.id })}
                    />
                  </Box>
                ) : (
                  row.original.count
                ),
            },
            {
              id: "meaning",
              header: t("meaning"),
              size: 550,
              grow: true,
              hasTextWrapping: true,
              Cell: ({ row }) =>
                row.original.group
                  ? ""
                  : t("failure." + row.original.id + "Hint"),
            },
          ],
        }}
      />
    </section>
  );
}
