"use client";

import { useMemo, useState, type MouseEvent } from "react";
import {
  Box,
  Button,
  Dialog,
  Link,
  MenuButton,
  MenuItem,
  Paragraph,
  Status,
  type StatusProps,
} from "@okta/odyssey-react-mui";
import { MoreIcon } from "@okta/odyssey-react-mui/icons";

import { ResourceDetailsDrawer } from "@/components/common/details-drawer";
import { ResourceStatus } from "@/components/common/status";
import { DetailsKeyValueItem } from "@/components/common/details-drawer/atoms/DetailsKeyValueItem";
import { DetailsKeyValueGrid } from "@/components/common/details-drawer/molecules/DetailsKeyValueGrid";
import {
  ListingPageTemplate,
  PlainTextTooltip,
  type ListingColumn,
  type ListingFilter,
  type ListingQueryResult,
} from "@/components/common/listing";
import { apiClient, type ToolListResponse } from "@/lib/apiClient";
import {
  getToolStatusFilterOptions,
  getToolStatusLabel as getStatusLabel,
} from "../../tool-status";
import { toolsDashboardStyles as styles } from "./styles";
import { toolsDashboardTranslations } from "./translations";
import { formatDateTime, getDateTime } from "@/lib/format-date-time";

type ToolServerRow = {
  id: string;
  name: string;
  owner: string;
  status: string;
  tool: ToolListResponse;
  toolNames: string[];
  toolsCount: number;
  updatedAt?: string | null;
};

const TOOL_REGISTRATION_SLACK_URL =
  "https://okta.enterprise.slack.com/archives/C0BMJVBS9L2";

const columnSizes = {
  actions: { grow: false, maxSize: 64, minSize: 56, width: 56 },
  name: { grow: 1.2, minSize: 240, width: 300 },
  owner: { grow: 0.8, maxSize: 280, minSize: 180, width: 220 },
  status: { grow: false, maxSize: 184, minSize: 136, width: 160 },
  tools: { grow: false, maxSize: 160, minSize: 112, width: 128 },
  updatedAt: { grow: false, maxSize: 240, minSize: 200, width: 220 },
} satisfies Record<string, Partial<ListingColumn<ToolServerRow>>>;

function formatOptionalValue(value: string | null | undefined) {
  return value?.trim() || toolsDashboardTranslations.common.notAvailable();
}

// Tool rows seeded by a database migration carry the migration's name as their owner (for example
// "alembic_migration_script"). That is not a person, so it reads as "System" instead. Matched by
// name so every migration-created row is covered without a data change.
function formatOwner(value: string | null | undefined) {
  const owner = value?.trim();
  if (owner && /alembic/i.test(owner)) {
    return toolsDashboardTranslations.common.system();
  }
  return formatOptionalValue(owner);
}

function formatDate(value: string | null | undefined) {
  return formatDateTime(
    value,
    toolsDashboardTranslations.common.notAvailable(),
  );
}

function getToolServerName(tool: ToolListResponse) {
  return formatOptionalValue(tool.mcpServerName ?? tool.name);
}

function getToolStatus(tool: ToolListResponse) {
  return tool.status?.trim().toLowerCase() || "active";
}

function getToolsCount(tool: ToolListResponse) {
  return tool.toolCount ?? tool.toolNames?.length ?? 0;
}

function getToolNames(toolNames: string[] | null | undefined) {
  return (toolNames ?? []).map((toolName) => toolName.trim()).filter(Boolean);
}

// The API returns one row per tool, so a server with several tools arrives as several rows.
// Rows describe the same server when both the name and the URL match. The URL keeps its casing:
// paths can be case-sensitive, so /TeamA/mcp and /teama/mcp are different endpoints.
function getServerKey(tool: ToolListResponse) {
  return [
    getToolServerName(tool).toLowerCase(),
    tool.mcpUrl?.trim() ?? "",
  ].join("|");
}

// A server is only as ready as its least ready tool, so any non-active row decides the status.
function mergeStatuses(tools: ToolListResponse[]): ToolListResponse["status"] {
  return (
    tools.find((tool) => getToolStatus(tool) !== "active")?.status ?? "active"
  );
}

function mergeToolsOfServer(tools: ToolListResponse[]): ToolListResponse {
  const [first] = tools;
  if (tools.length === 1) return first;

  const toolNames = Array.from(
    new Set(tools.flatMap((tool) => getToolNames(tool.toolNames))),
  ).sort((a, b) => a.localeCompare(b));
  // Tools that name themselves are counted through the de-duplicated list; a tool without
  // names still contributes the count the API gave it.
  const unnamedToolCount = tools
    .filter((tool) => !getToolNames(tool.toolNames).length)
    .reduce((total, tool) => total + (tool.toolCount ?? 0), 0);
  const lastModified = tools
    .filter((tool) => tool.lastModifiedDate)
    .sort(
      (a, b) =>
        new Date(b.lastModifiedDate!).getTime() -
        new Date(a.lastModifiedDate!).getTime(),
    )[0];
  // Date and owner come from the same tool, so a newest tool with no owner shows N/A instead
  // of being credited to an older tool's owner.
  const lastUpdate = lastModified ?? first;

  return {
    ...first,
    lastModifiedDate: lastUpdate.lastModifiedDate,
    lastModifiedUser: lastUpdate.lastModifiedUser,
    status: mergeStatuses(tools),
    toolCount: toolNames.length + unnamedToolCount,
    toolNames,
  };
}

function mapToolRows(tools: ToolListResponse[]): ToolServerRow[] {
  const toolsByServer = new Map<string, ToolListResponse[]>();
  for (const tool of tools) {
    const key = getServerKey(tool);
    toolsByServer.set(key, [...(toolsByServer.get(key) ?? []), tool]);
  }

  return Array.from(toolsByServer.values()).map((serverTools) => {
    const tool = mergeToolsOfServer(serverTools);

    return {
      id: tool.id,
      name: getToolServerName(tool),
      owner: formatOwner(tool.lastModifiedUser),
      status: getToolStatus(tool),
      tool,
      toolNames: getToolNames(tool.toolNames),
      toolsCount: getToolsCount(tool),
      updatedAt: tool.lastModifiedDate,
    };
  });
}

function useToolsList(
  options?: unknown,
): ListingQueryResult<ToolListResponse[]> {
  return apiClient.tools.useList(
    options as Parameters<typeof apiClient.tools.useList>[0],
  );
}

function ServerNameCell({
  onOpenDetails,
  row,
}: {
  onOpenDetails: (tool: ToolListResponse) => void;
  row: ToolServerRow;
}) {
  const handleClick = (event: MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    onOpenDetails(row.tool);
  };

  return (
    <Link
      href={"#" + encodeURIComponent(row.id)}
      onClick={handleClick}
    >
      {row.name}
    </Link>
  );
}

function StatusCell({ status }: { status: string }) {
  return (
    <ResourceStatus
      label={getStatusLabel(status)}
      status={status}
    />
  );
}

function ToolsCountCell({ row }: { row: ToolServerRow }) {
  if (row.toolNames.length === 0) return <>{row.toolsCount.toLocaleString()}</>;

  return (
    <PlainTextTooltip text={row.toolNames.join(", ")}>
      {row.toolsCount.toLocaleString()}
    </PlainTextTooltip>
  );
}

function ToolRowActions({ onViewDetails }: { onViewDetails: () => void }) {
  return (
    <MenuButton
      ariaLabel={toolsDashboardTranslations.actions.viewDetails()}
      buttonVariant="floating"
      endIcon={<MoreIcon />}
      menuAlignment="right"
      size="small"
    >
      <MenuItem onClick={onViewDetails}>
        {toolsDashboardTranslations.actions.viewDetails()}
      </MenuItem>
      <MenuItem isDisabled>
        {toolsDashboardTranslations.actions.edit()}
      </MenuItem>
      <MenuItem
        isDisabled
        variant="destructive"
      >
        {toolsDashboardTranslations.actions.delete()}
      </MenuItem>
    </MenuButton>
  );
}

function getAuthMethodLabel(authMethod: string | null | undefined) {
  const normalizedAuthMethod = authMethod?.trim().toLowerCase();

  if (normalizedAuthMethod === "api_key")
    return toolsDashboardTranslations.auth.apiKey();
  if (normalizedAuthMethod === "m2m_auth0")
    return toolsDashboardTranslations.auth.m2mAuth0();
  if (normalizedAuthMethod === "okta_bearer")
    return toolsDashboardTranslations.auth.oktaBearer();
  if (normalizedAuthMethod === "okta_agent_delegated")
    return toolsDashboardTranslations.auth.oktaAgentDelegated();
  if (normalizedAuthMethod === "okta_workload")
    return toolsDashboardTranslations.auth.oktaWorkload();
  if (normalizedAuthMethod === "none")
    return toolsDashboardTranslations.auth.none();

  return formatOptionalValue(authMethod);
}

function getHealthLabel(data: unknown) {
  if (!data || typeof data !== "object")
    return toolsDashboardTranslations.health.available();

  const health = data as { healthy?: unknown; status?: unknown };
  if (health.healthy === true)
    return toolsDashboardTranslations.health.healthy();
  if (health.healthy === false)
    return toolsDashboardTranslations.health.unhealthy();
  if (typeof health.status === "string") return health.status;

  return toolsDashboardTranslations.health.available();
}

function getHealthSeverity(data: unknown): StatusProps["severity"] {
  if (!data || typeof data !== "object") return "info";

  const health = data as { healthy?: unknown; status?: unknown };
  if (health.healthy === true) return "success";
  if (health.healthy === false) return "error";
  if (typeof health.status === "string") {
    const status = health.status.toLowerCase();
    if (["ok", "healthy", "success"].includes(status)) return "success";
    if (["error", "failed", "unhealthy"].includes(status)) return "error";
  }

  return "info";
}

function ToolHealthCheckField({ mcpUrl }: { mcpUrl?: string | null }) {
  const healthcheck = apiClient.tools.useHealthcheck({ mcpUrl });

  if (!mcpUrl) {
    return (
      <Paragraph>{toolsDashboardTranslations.common.notAvailable()}</Paragraph>
    );
  }

  if (healthcheck.isLoading || healthcheck.isFetching) {
    return (
      <Paragraph>{toolsDashboardTranslations.health.checking()}</Paragraph>
    );
  }

  if (healthcheck.isError) {
    return <Paragraph>{toolsDashboardTranslations.health.error()}</Paragraph>;
  }

  return (
    <Status
      label={getHealthLabel(healthcheck.data)}
      severity={getHealthSeverity(healthcheck.data)}
      variant="pill"
    />
  );
}

function ToolNamesList({ toolNames }: { toolNames: string[] }) {
  if (!toolNames.length)
    return <>{toolsDashboardTranslations.common.notAvailable()}</>;

  return (
    <Box
      aria-label={toolsDashboardTranslations.drawer.tools()}
      component="ul"
      sx={styles.toolList}
    >
      {toolNames.map((toolName) => (
        <Box
          component="li"
          key={toolName}
          sx={styles.toolListItem}
        >
          {toolName}
        </Box>
      ))}
    </Box>
  );
}

function ToolDrawerDetails({ tool }: { tool: ToolListResponse }) {
  const status = getToolStatus(tool);

  return (
    <DetailsKeyValueGrid>
      <DetailsKeyValueItem
        label={toolsDashboardTranslations.drawer.status()}
        value={
          <ResourceStatus
            label={getStatusLabel(status)}
            status={status}
          />
        }
      />
      <DetailsKeyValueItem
        label={toolsDashboardTranslations.drawer.healthCheck()}
        value={<ToolHealthCheckField mcpUrl={tool.mcpUrl} />}
      />
      <DetailsKeyValueItem
        label={toolsDashboardTranslations.drawer.mcpUrl()}
        value={formatOptionalValue(tool.mcpUrl)}
      />
      <DetailsKeyValueItem
        label={toolsDashboardTranslations.drawer.authMethod()}
        value={getAuthMethodLabel(tool.authMethod)}
      />
      <DetailsKeyValueItem
        label={toolsDashboardTranslations.drawer.owner()}
        value={formatOwner(tool.lastModifiedUser)}
      />
      <DetailsKeyValueItem
        label={toolsDashboardTranslations.drawer.lastUpdated()}
        value={formatDate(tool.lastModifiedDate)}
      />
      <DetailsKeyValueItem
        label={toolsDashboardTranslations.drawer.tools()}
        span="full"
        value={<ToolNamesList toolNames={getToolNames(tool.toolNames)} />}
      />
    </DetailsKeyValueGrid>
  );
}

function RegisterToolDisabledDialog({
  isOpen,
  onClose,
}: {
  isOpen: boolean;
  onClose: () => void;
}) {
  return (
    <Dialog
      isOpen={isOpen}
      onClose={() => onClose()}
      primaryCallToActionComponent={
        <Button
          label={toolsDashboardTranslations.dialog.close()}
          onClick={onClose}
          variant="primary"
        />
      }
      title={toolsDashboardTranslations.dialog.title()}
    >
      <Paragraph>{toolsDashboardTranslations.dialog.description()}</Paragraph>
      <Paragraph>
        {toolsDashboardTranslations.dialog.requestPrefix()}{" "}
        <Link
          href={TOOL_REGISTRATION_SLACK_URL}
          rel="noreferrer"
          target="_blank"
        >
          {toolsDashboardTranslations.dialog.slackChannel()}
        </Link>
        {toolsDashboardTranslations.dialog.requestSuffix()}
      </Paragraph>
    </Dialog>
  );
}

export function ToolsDashboard() {
  const [isRegisterDialogOpen, setIsRegisterDialogOpen] = useState(false);
  const [selectedTool, setSelectedTool] = useState<ToolListResponse>();

  const columns = useMemo<ListingColumn<ToolServerRow>[]>(
    () => [
      {
        accessor: (row) => row.name,
        header: toolsDashboardTranslations.columns.serverName(),
        sortLabel: toolsDashboardTranslations.sortLabels.serverName(),
        id: "name",
        renderCell: (row) => (
          <ServerNameCell
            onOpenDetails={setSelectedTool}
            row={row}
          />
        ),
        ...columnSizes.name,
      },
      {
        accessor: (row) => row.status,
        header: toolsDashboardTranslations.columns.status(),
        sortLabel: toolsDashboardTranslations.sortLabels.status(),
        id: "status",
        renderCell: (row) => <StatusCell status={row.status} />,
        ...columnSizes.status,
      },
      {
        accessor: (row) => row.toolsCount,
        header: toolsDashboardTranslations.columns.tools(),
        sortLabel: toolsDashboardTranslations.sortLabels.tools(),
        id: "tools",
        renderCell: (row) => <ToolsCountCell row={row} />,
        sortValue: (row) => row.toolsCount,
        ...columnSizes.tools,
      },
      {
        accessor: (row) => row.owner,
        header: toolsDashboardTranslations.columns.owner(),
        sortLabel: toolsDashboardTranslations.sortLabels.owner(),
        id: "owner",
        ...columnSizes.owner,
      },
      {
        accessor: (row) => row.updatedAt,
        header: toolsDashboardTranslations.columns.updatedAt(),
        sortLabel: toolsDashboardTranslations.sortLabels.updatedAt(),
        id: "updatedAt",
        renderCell: (row) => formatDate(row.updatedAt),
        sortValue: (row) => getDateTime(row.updatedAt),
        ...columnSizes.updatedAt,
      },
      {
        enableSorting: false,
        header: "",
        id: "actions",
        renderCell: (row) => (
          <ToolRowActions onViewDetails={() => setSelectedTool(row.tool)} />
        ),
        ...columnSizes.actions,
      },
    ],
    [],
  );

  const filters = (rows: ToolServerRow[]): ListingFilter<ToolServerRow>[] => [
    {
      id: "status",
      label: toolsDashboardTranslations.filters.status(),
      matcher: (row, value) => {
        const selected = Array.isArray(value) ? value : [value];
        return selected.includes(row.status);
      },
      options: getToolStatusFilterOptions(rows.map((row) => row.status)),
      variant: "multi-select",
    },
  ];

  return (
    <>
      <ListingPageTemplate<ToolServerRow, ToolListResponse[]>
        columns={columns}
        density="comfortable"
        description={toolsDashboardTranslations.page.description()}
        emptyState={{
          description: toolsDashboardTranslations.page.emptyDescription(),
          primaryAction: {
            label: toolsDashboardTranslations.actions.register(),
            onClick: () => setIsRegisterDialogOpen(true),
          },
          title: toolsDashboardTranslations.page.emptyTitle(),
        }}
        errorState={{
          description: toolsDashboardTranslations.page.errorDescription(),
          title: toolsDashboardTranslations.page.errorTitle(),
        }}
        filters={filters}
        getRowId={(row) => row.id}
        isFullWidth
        noResultsState={{
          description: toolsDashboardTranslations.page.noResultsDescription(),
          title: toolsDashboardTranslations.page.noResultsTitle(),
        }}
        pagination={{ pageSize: 10 }}
        primaryAction={{
          label: toolsDashboardTranslations.actions.register(),
          onClick: () => setIsRegisterDialogOpen(true),
        }}
        search={{ label: toolsDashboardTranslations.page.searchLabel() }}
        source={{
          selectRows: mapToolRows,
          type: "query",
          useList: useToolsList,
        }}
        title={toolsDashboardTranslations.page.title()}
      />
      <ResourceDetailsDrawer<unknown, ToolListResponse, ToolListResponse>
        isOpen={Boolean(selectedTool)}
        onClose={() => setSelectedTool(undefined)}
        renderDetails={(tool) => <ToolDrawerDetails tool={tool} />}
        source={{ data: selectedTool, type: "data" }}
        title={(state) =>
          state.data
            ? getToolServerName(state.data)
            : toolsDashboardTranslations.drawer.titleFallback()
        }
        size="lg"
      />
      <RegisterToolDisabledDialog
        isOpen={isRegisterDialogOpen}
        onClose={() => setIsRegisterDialogOpen(false)}
      />
    </>
  );
}
