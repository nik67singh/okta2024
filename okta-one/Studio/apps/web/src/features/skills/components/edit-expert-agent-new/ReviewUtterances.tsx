import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { Box, Button, Pagination, Status } from "@okta/odyssey-react-mui";
import { DataFilters } from "@okta/odyssey-react-mui/labs";
import {
  ChevronDownIcon,
  ChevronRightIcon,
} from "@okta/odyssey-react-mui/icons";
import { DismissibleCallout } from "@/components/common/feedback";
import { PlainTextTooltip } from "@/components/common/listing";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { formatDate } from "../../format-date";
import type { ExpertAgentDraft } from "../create-expert-agent-new/types";
import {
  getHighestSimilarity,
  getRowSeverity,
  SEVERITY_BADGE_COLOR,
  type UtteranceCollisionMatches,
} from "./collision-matches";
import { UtteranceCollisionDetails } from "./UtteranceCollisionDetails";
import { reviewUtterancesStyles as styles } from "./index.styles";
import { editExpertAgentNewTranslations as t } from "./translations";
import { useUtteranceTableControls } from "./use-utterance-table-controls";
import { ReviewSectionHeading } from "./ReviewSectionHeading";
import type { UtteranceResponse } from "@/lib/apiClient";
import { UtteranceUpdaterCell } from "./UtteranceUpdaterCell";

const EMPTY_UTTERANCES: readonly UtteranceResponse[] = [];

const SEVERITY_LABEL = {
  high: () => t.collision.high(),
  medium: () => t.collision.medium(),
  low: () => t.collision.low(),
} as const;

export function ReadOnlyUtterancesTable({
  utterances,
  collisionMatches,
  hasCheckedCollisions,
  persistedUtterances = EMPTY_UTTERANCES,
  localUtteranceMetadata,
  isChecking = false,
  showCollisionColumn = true,
}: {
  utterances: readonly string[];
  collisionMatches: UtteranceCollisionMatches;
  hasCheckedCollisions: boolean;
  persistedUtterances?: readonly UtteranceResponse[];
  localUtteranceMetadata?: ExpertAgentDraft["localUtteranceMetadata"];
  isChecking?: boolean;
  showCollisionColumn?: boolean;
}) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  useEffect(() => setExpanded({}), [collisionMatches]);
  const rows = useMemo(
    () =>
      utterances.map((utterance, index) => {
        const key = utterance.trim().toLowerCase();
        const collisions = Object.hasOwn(collisionMatches, key)
          ? collisionMatches[key]
          : undefined;
        const persisted = persistedUtterances.find(
          (item) => item.utterance_text.trim() === utterance.trim(),
        );
        const updatedAt =
          persisted?.updated_at ??
          localUtteranceMetadata?.[utterance.trim()]?.updated_at;
        return {
          utterance,
          index,
          key,
          collisions,
          // Empty fallback, not a translated "N/A" string — UtteranceUpdaterCell already
          // renders "-" for an empty value, so there is no separate empty-state copy to add.
          lastModifiedOn: formatDate(updatedAt, ""),
          severity: getRowSeverity(collisions ?? []),
        };
      }),
    [collisionMatches, utterances, persistedUtterances, localUtteranceMetadata],
  );
  const {
    search,
    filters,
    handleFiltersChange,
    handleSearchChange,
    filteredRows,
    visibleRows,
    pageIndex,
    pageSize,
    maxPageIndex,
    onPaginationChange,
  } = useUtteranceTableControls(rows, collisionMatches, showCollisionColumn);
  const toggleExpanded = useCallback((key: string) => {
    setExpanded((current) => ({ ...current, [key]: !current[key] }));
  }, []);
  const columnCount = showCollisionColumn ? 4 : 2;

  return (
    <Box sx={styles.root}>
      <section aria-label={t.review.utteranceFilters()}>
        <DataFilters
          defaultSearchTerm={search}
          filters={filters}
          onChangeFilters={handleFiltersChange}
          onChangeSearch={handleSearchChange}
          searchFieldLabel={t.table.searchUtterances()}
        />
      </section>
      <Box
        sx={[
          styles.table,
          !showCollisionColumn && styles.tableWithoutCollision,
        ]}
      >
        <table
          aria-label={t.utterances.title(rows.length)}
          aria-busy={isChecking}
        >
          <thead>
            <tr>
              {showCollisionColumn ? (
                <th
                  scope="col"
                  aria-label={t.review.collisionDetails()}
                />
              ) : null}
              <th scope="col">{t.table.utterances()}</th>
              <th scope="col">{t.table.lastModifiedOn()}</th>
              {showCollisionColumn ? (
                <th scope="col">{t.table.collision()}</th>
              ) : null}
            </tr>
          </thead>
          <tbody>
            {visibleRows.map((row) => (
              <Fragment key={`${row.index}-${row.key}`}>
                <tr>
                  {showCollisionColumn ? (
                    <td>
                      {row.collisions?.length ? (
                        <Button
                          ariaExpanded={Boolean(expanded[row.key])}
                          ariaLabel={
                            expanded[row.key]
                              ? t.collision.collapseUtterance()
                              : t.collision.expandUtterance()
                          }
                          label=""
                          onClick={() => toggleExpanded(row.key)}
                          startIcon={
                            expanded[row.key] ? (
                              <ChevronDownIcon />
                            ) : (
                              <ChevronRightIcon />
                            )
                          }
                          variant="floating"
                        />
                      ) : null}
                    </td>
                  ) : null}
                  <td>
                    <PlainTextTooltip
                      placement="bottom"
                      text={row.utterance}
                    >
                      {row.utterance}
                    </PlainTextTooltip>
                  </td>
                  <td>
                    <UtteranceUpdaterCell value={row.lastModifiedOn} />
                  </td>
                  {showCollisionColumn ? (
                    <td>
                      {row.severity && row.collisions ? (
                        <Status
                          label={`${SEVERITY_LABEL[row.severity]()}: ${getHighestSimilarity(row.collisions)}%`}
                          severity={
                            SEVERITY_BADGE_COLOR[
                              row.severity as "high" | "medium" | "low"
                            ]
                          }
                          variant="pill"
                        />
                      ) : hasCheckedCollisions &&
                        row.collisions !== undefined ? (
                        <Box sx={styles.uncheckedCollision}>
                          {t.collision.noneFound()}
                        </Box>
                      ) : (
                        <Box sx={styles.uncheckedCollision}>
                          {t.collision.unchecked()}
                        </Box>
                      )}
                    </td>
                  ) : null}
                </tr>
                {showCollisionColumn &&
                expanded[row.key] &&
                row.collisions?.length ? (
                  <tr>
                    <td colSpan={columnCount}>
                      <UtteranceCollisionDetails collisions={row.collisions} />
                    </td>
                  </tr>
                ) : null}
              </Fragment>
            ))}
            {!filteredRows.length ? (
              <tr>
                <td colSpan={columnCount}>
                  <Box sx={styles.empty}>{t.table.empty()}</Box>
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
        <Box sx={styles.footer}>
          <Pagination
            currentRowsCount={visibleRows.length}
            isMoreDisabled={pageIndex >= maxPageIndex}
            maxPageIndex={maxPageIndex}
            onPaginationChange={onPaginationChange}
            pageIndex={pageIndex}
            pageSize={pageSize}
            totalRows={filteredRows.length}
            variant="paged"
          />
        </Box>
      </Box>
    </Box>
  );
}

export function ReviewUtterances({
  context,
  collisionMatches,
  hasCheckedCollisions,
  persistedUtterances = EMPTY_UTTERANCES,
  localUtteranceMetadata,
  isChecking = false,
}: {
  context: WorkflowStepContext<ExpertAgentDraft>;
  collisionMatches: UtteranceCollisionMatches;
  hasCheckedCollisions: boolean;
  persistedUtterances?: readonly UtteranceResponse[];
  localUtteranceMetadata?: ExpertAgentDraft["localUtteranceMetadata"];
  isChecking?: boolean;
}) {
  const { utterances } = context.data;
  const collisions = utterances.map(
    (utterance) => collisionMatches[utterance.trim().toLowerCase()],
  );
  const highCount = collisions.filter(
    (matches) => getRowSeverity(matches ?? []) === "high",
  ).length;
  const hasPending =
    !hasCheckedCollisions ||
    !utterances.length ||
    collisions.some((matches) => matches === undefined);
  const hasMedium = collisions.some(
    (matches) => getRowSeverity(matches ?? []) === "medium",
  );
  const editUtterances = useCallback(
    () => context.goToStep("utterances"),
    [context],
  );

  return (
    <Box sx={styles.root}>
      <ReviewSectionHeading
        title={t.utterances.title(utterances.length)}
        editLabel={t.review.editUtterances()}
        onEdit={editUtterances}
      />
      {isChecking ? null : highCount > 0 ? (
        <DismissibleCallout
          role="alert"
          severity="error"
          text={t.collision.highCollisionNotice(highCount)}
        />
      ) : hasPending ? (
        <DismissibleCallout
          role="status"
          severity="info"
          text={t.review.runCollisionChecks()}
        />
      ) : hasMedium ? (
        <DismissibleCallout
          role="status"
          severity="warning"
          text={t.review.mediumCollisionNotice()}
        />
      ) : (
        <DismissibleCallout
          role="status"
          severity="success"
          text={t.collision.noConflicts()}
        />
      )}
      <ReadOnlyUtterancesTable
        utterances={utterances}
        collisionMatches={collisionMatches}
        hasCheckedCollisions={hasCheckedCollisions}
        persistedUtterances={persistedUtterances}
        localUtteranceMetadata={localUtteranceMetadata}
        isChecking={isChecking}
      />
    </Box>
  );
}
