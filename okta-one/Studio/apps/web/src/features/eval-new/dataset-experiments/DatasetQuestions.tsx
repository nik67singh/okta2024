"use client";
import { DismissibleCallout } from "@/components/common/feedback";
import { useCallback, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Box,
  Button,
  CircularProgress,
  EmptyState,
  Heading4,
  Paragraph,
} from "@okta/odyssey-react-mui";
import type { DataGetDataType } from "@okta/odyssey-react-mui/labs";
import { ListingDataViewTable } from "@/components/common/listing/organisms/ListingDataViewTable";
import { PlainTextTooltip } from "@/components/common/listing/atoms/PlainTextTooltip";
import type { DatasetQuestion } from "@/lib/studioApi/eval-datasets";
import { detailText as t, questionFields } from "./detail-utils";
import { datasetStyles, experimentStyles } from "./datasets.styles";
import { DetailMissingValue } from "./DetailTableFeedback";
import {
  fetchDownloadQuestions,
  useDatasetDownload,
} from "./useDatasetDownload";

function QuestionText({ text }: { text: string }) {
  if (!text) return <DetailMissingValue />;
  return <PlainTextTooltip text={text}>{text}</PlainTextTooltip>;
}

export function DatasetQuestions({
  datasetId,
  onUpload,
  canUpload = true,
  newExperimentAction,
}: {
  datasetId: string;
  onUpload?: () => void;
  canUpload?: boolean;
  newExperimentAction?: ReactNode;
}) {
  const query = useQuery({
    queryKey: ["studio", "eval", "allQuestions", datasetId],
    queryFn: ({ signal }) => fetchDownloadQuestions(datasetId, signal),
  });
  const download = useDatasetDownload(datasetId);
  const [totalRows, setTotalRows] = useState(0);
  const getData = useCallback(
    async (params: DataGetDataType) => {
      const search = params.search?.trim().toLowerCase() ?? "";
      const matches = (query.data ?? []).filter((question) => {
        if (!search) return true;
        return Object.values(questionFields(question)).some((value) =>
          value.toLowerCase().includes(search),
        );
      });
      setTotalRows(matches.length);
      const size = params.resultsPerPage ?? 10;
      const start = ((params.page ?? 1) - 1) * size;
      return matches.slice(start, start + size);
    },
    [query.data],
  );
  return (
    <Box sx={experimentStyles.root}>
      {/* Same heading as the Experiments tab, so the two tabs read alike (BTGAI-3911). */}
      <Heading4>
        {t("questions")}
        {query.data ? ` (${query.data.length})` : ""}
      </Heading4>
      {download.hasError && (
        <DismissibleCallout
          severity="error"
          role="alert"
          text={t("downloadError")}
        />
      )}
      {query.isError && (
        <>
          <DismissibleCallout
            severity="error"
            role="alert"
            text={t("questionsError")}
          />
          <Button
            variant="secondary"
            label={t("retry")}
            onClick={() => void query.refetch()}
          />
        </>
      )}
      {query.isError && !query.data ? null : !query.isLoading &&
        !query.data?.length ? (
        <>
          {newExperimentAction && (
            <Box sx={datasetStyles.toolbar}>{newExperimentAction}</Box>
          )}
          <Box sx={experimentStyles.emptyState}>
            <EmptyState
              heading={t("questionsEmpty")}
              description={t("questionsEmptyDescription")}
              PrimaryCallToActionComponent={
                <Button
                  label={t("uploadDataset")}
                  variant="primary"
                  isDisabled={!canUpload}
                  onClick={onUpload}
                />
              }
            />
          </Box>
        </>
      ) : (
        <ListingDataViewTable<DatasetQuestion>
          isLoading={query.isLoading}
          isEmpty={false}
          getData={getData}
          getRowId={(row) => row.id}
          hasSearch
          searchFieldLabel={t("searchQuestions")}
          hasPagination
          resultsPerPage={10}
          totalRows={totalRows}
          isNoResults={!query.isLoading && totalRows === 0}
          noResultsPlaceholder={
            <Paragraph>{t("noMatchingQuestions")}</Paragraph>
          }
          additionalActionButton={
            <Box sx={datasetStyles.toolbar}>
              <Button
                variant="secondary"
                label={t("downloadQuestions")}
                isDisabled={query.isLoading || download.isDownloading}
                startIcon={
                  download.isDownloading ? (
                    <CircularProgress ariaLabel={t("downloading")} />
                  ) : undefined
                }
                onClick={() => void download.download()}
              />
              {newExperimentAction}
            </Box>
          }
          tableLayoutOptions={{
            columns: [
              {
                accessorKey: "inputs",
                header: t("question"),
                size: 360,
                grow: 1,
                Cell: ({ row }) => (
                  <QuestionText text={questionFields(row.original).input} />
                ),
              },
              {
                accessorKey: "outputs",
                header: t("expectedOutput"),
                size: 520,
                grow: 2,
                Cell: ({ row }) => {
                  const answer = questionFields(row.original).expectedOutput;
                  return answer ? (
                    <PlainTextTooltip text={answer}>{answer}</PlainTextTooltip>
                  ) : (
                    <DetailMissingValue />
                  );
                },
              },
              {
                accessorKey: "metadata",
                header: t("expectedSkill"),
                size: 210,
                Cell: ({ row }) =>
                  questionFields(row.original).expectedSkill || (
                    <DetailMissingValue />
                  ),
              },
            ],
            hasSorting: false,
          }}
        />
      )}
    </Box>
  );
}
