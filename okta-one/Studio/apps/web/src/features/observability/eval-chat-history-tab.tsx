"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Box, Button, Heading4, Paragraph } from "@okta/odyssey-react-mui";
import { DownloadIcon } from "@okta/odyssey-react-mui/icons";
import type { DataGetDataType } from "@okta/odyssey-react-mui/labs";

import { DismissibleCallout } from "@/components/common/feedback";
import { ListingDataViewFrame } from "@/components/common/listing/molecules/ListingDataViewFrame";
import { ListingDataViewTable } from "@/components/common/listing/organisms/ListingDataViewTable";
import { oktaOneApi, type OktaOneThread } from "@/lib/oktaOneApi";
import { observabilityT } from "./translations";

const PAGE_SIZE = 10;

export function EvalChatHistoryTab() {
  const [threads, setThreads] = useState<OktaOneThread[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadThreads = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await oktaOneApi.threads({ limit: 500, offset: 0 });
      setThreads(response.threads);
    } catch {
      setError(observabilityT.evalChatHistory.loadError());
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadThreads();
  }, [loadThreads]);

  const getData = useCallback(
    ({ page, resultsPerPage, search }: DataGetDataType) => {
      const query = (search ?? "").trim().toLocaleLowerCase();
      const matching = query
        ? threads.filter((thread) =>
            [thread.title, thread.thread_id].some((value) =>
              value.toLocaleLowerCase().includes(query),
            ),
          )
        : threads;
      const size = resultsPerPage ?? PAGE_SIZE;
      const currentPage = Math.max(page ?? 1, 1);
      return matching.slice((currentPage - 1) * size, currentPage * size);
    },
    [threads],
  );

  const columns = useMemo(
    () => [
      {
        accessorKey: "title",
        header: observabilityT.evalChatHistory.columns.question(),
        grow: 2,
        size: 360,
      },
      {
        accessorKey: "metadata.pinned_skill_ids",
        header: observabilityT.evalChatHistory.columns.agentsSelected(),
        size: 240,
        Cell: ({ row }: { row: { original: OktaOneThread } }) =>
          observabilityT.evalChatHistory.agentCount(
            row.original.metadata.pinned_skill_ids?.length ?? 0,
          ),
      },
      {
        accessorKey: "thread_id",
        header: observabilityT.evalChatHistory.columns.threadId(),
        grow: 1,
        size: 300,
      },
    ],
    [],
  );

  return (
    <Box
      component="section"
      aria-labelledby="eval-chat-history-heading"
    >
      {error ? (
        <Box sx={{ mb: 3 }}>
          <DismissibleCallout
            role="alert"
            severity="error"
            text={error}
            linkText={observabilityT.common.retry()}
            onLinkClick={(event) => {
              event.preventDefault();
              void loadThreads();
            }}
          />
        </Box>
      ) : null}
      <ListingDataViewFrame>
        <Box
          sx={{
            alignItems: "center",
            display: "flex",
            justifyContent: "space-between",
            px: 3,
            pt: 3,
          }}
        >
          <Heading4 id="eval-chat-history-heading">
            {observabilityT.evalChatHistory.title()}
          </Heading4>
          <Button
            isDisabled
            label={observabilityT.evalChatHistory.download()}
            startIcon={<DownloadIcon />}
            tooltipText={observabilityT.evalChatHistory.downloadUnavailable()}
            variant="secondary"
          />
        </Box>
        <ListingDataViewTable<OktaOneThread>
          getData={getData}
          getRowId={(row) => row.thread_id}
          hasPagination
          hasSearch
          isEmpty={!isLoading && threads.length === 0}
          isLoading={isLoading}
          noResultsPlaceholder={
            <Paragraph>{observabilityT.evalChatHistory.empty()}</Paragraph>
          }
          resultsPerPage={PAGE_SIZE}
          searchFieldLabel={observabilityT.common.search()}
          tableLayoutOptions={{ columns, hasSorting: false }}
          totalRows={threads.length}
        />
      </ListingDataViewFrame>
    </Box>
  );
}
