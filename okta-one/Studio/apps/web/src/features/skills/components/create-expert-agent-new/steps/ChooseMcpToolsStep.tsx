import { useCallback, useEffect, useMemo, useState } from "react";
import { Box, Heading4, Paragraph } from "@okta/odyssey-react-mui";
import { DataView, type DataGetDataType } from "@okta/odyssey-react-mui/labs";
import { DismissibleCallout } from "@/components/common/feedback";
import { ResourceStatus } from "@/components/common/status";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { apiClient, type ToolResponse } from "@/lib/apiClient";
import { getToolStatusLabel } from "@/features/tools/tool-status";
import { DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE } from "../constants";
import { createExpertAgentNewTranslations as t } from "../translations";
import type { ExpertAgentDraft, RowSelectionState } from "../types";
import { chooseMcpToolsStepStyles as styles } from "./ChooseMcpToolsStep.styles";

type ChooseMcpToolsStepProps = {
  context: WorkflowStepContext<ExpertAgentDraft>;
};

// A tool's description and parameters are not shown while creating or editing a coworker skill
// (BTGAI-4145): what goes in each field is still undecided. The data stays on the API response; the
// table shows the tool, its server and its status.
type ToolRow = {
  id: string;
  serverName: string;
  status: string;
  toolName: string;
};

function getToolRows(tools: ToolResponse[]): ToolRow[] {
  return tools.map((tool) => ({
    id: tool.id,
    serverName: tool.mcpServerName ?? tool.name,
    status: tool.status ?? "-",
    toolName: (tool.toolNames?.[0] ?? "-").replaceAll("_", "-"),
  }));
}

function StatusCell({ status }: { status: string }) {
  return (
    <ResourceStatus
      label={getToolStatusLabel(status)}
      status={status}
    />
  );
}

export function ChooseMcpToolsStep({ context }: ChooseMcpToolsStepProps) {
  const [isLoadErrorDismissed, setIsLoadErrorDismissed] = useState(false);
  const toolsQuery = apiClient.tools.useList();
  const [filteredRowsCount, setFilteredRowsCount] = useState(0);
  const rows = useMemo(
    () => getToolRows(toolsQuery.data ?? []),
    [toolsQuery.data],
  );
  useEffect(() => {
    setFilteredRowsCount(rows.length);
  }, [rows.length]);

  const selectedToolIds = useMemo(
    () =>
      Object.fromEntries(
        rows
          .filter((row) => context.data.selectedToolIds.includes(row.id))
          .map((row) => [row.id, true]),
      ),
    [context.data.selectedToolIds, rows],
  );

  const getData = useCallback(
    async ({
      page = 1,
      resultsPerPage = DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE,
      search,
    }: DataGetDataType) => {
      const normalizedSearch = search?.trim().toLowerCase() ?? "";
      const matchingRows = normalizedSearch
        ? rows.filter((row) =>
            [row.serverName, row.toolName, row.status].some((value) =>
              value.toLowerCase().includes(normalizedSearch),
            ),
          )
        : rows;
      await Promise.resolve();
      setFilteredRowsCount((currentCount) =>
        currentCount === matchingRows.length
          ? currentCount
          : matchingRows.length,
      );
      const start = (page - 1) * resultsPerPage;
      return matchingRows.slice(start, start + resultsPerPage);
    },
    [rows],
  );

  const dismissLoadError = useCallback(() => {
    setIsLoadErrorDismissed(true);
  }, []);

  const handleRowSelectionChange = useCallback(
    (selection: RowSelectionState) => {
      context.updateData({
        selectedToolIds: rows
          .filter((row) => selection[row.id])
          .map((row) => row.id),
      });
    },
    [context, rows],
  );

  const columns = useMemo(
    () => [
      {
        accessorKey: "toolName",
        grow: 1,
        header: t.mcpTools.columns.toolName(),
        minSize: 140,
        size: 180,
      },
      {
        accessorKey: "serverName",
        grow: 1,
        header: t.mcpTools.columns.serverName(),
        minSize: 120,
        size: 160,
      },
      {
        Cell: ({ row }: { row: { original: ToolRow } }) => (
          <StatusCell status={row.original.status} />
        ),
        accessorKey: "status",
        grow: 0,
        header: t.mcpTools.columns.status(),
        minSize: 96,
        size: 110,
      },
    ],
    [],
  );

  return (
    <Box
      data-testid="choose-mcp-tools-step"
      sx={styles.root}
    >
      <Box sx={styles.table}>
        <Heading4>{t.mcpTools.title()}</Heading4>
        <p className="lite-paragraph">{t.mcpTools.description()}</p>
        {toolsQuery.isError && !isLoadErrorDismissed ? (
          <DismissibleCallout
            closeLabel={t.actions.dismissNotice()}
            onClose={dismissLoadError}
            role="alert"
            severity="error"
            text={t.mcpTools.error()}
            title={t.mcpTools.title()}
          />
        ) : rows.length === 0 && !toolsQuery.isLoading ? (
          <Paragraph>{t.mcpTools.empty()}</Paragraph>
        ) : (
          <DataView<ToolRow>
            availableLayouts={["table"]}
            getData={getData}
            getRowId={(row) => row.id}
            hasPagination
            hasRowSelection
            hasSearch
            initialLayout="table"
            isEmpty={false}
            isLoading={toolsQuery.isLoading}
            onRowSelectionChange={handleRowSelectionChange}
            rowSelection={selectedToolIds}
            resultsPerPage={DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE}
            searchFieldLabel={t.mcpTools.search()}
            tableLayoutOptions={{
              columns,
              hasColumnResizing: true,
            }}
            totalRows={filteredRowsCount}
          />
        )}
      </Box>
    </Box>
  );
}
