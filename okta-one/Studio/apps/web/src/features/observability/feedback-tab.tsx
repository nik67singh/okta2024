"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import {
  Box,
  Button,
  DatePicker,
  Heading4,
  IconWithTooltip,
  Paragraph,
  Status,
} from "@okta/odyssey-react-mui";
import { DownloadIcon } from "@okta/odyssey-react-mui/icons";
import type {
  DataFilter,
  DataGetDataType,
  UpdateFiltersOrValues,
} from "@okta/odyssey-react-mui/labs";

import { DismissibleCallout } from "@/components/common/feedback";
import { ListingDataViewFrame } from "@/components/common/listing/molecules/ListingDataViewFrame";
import { ListingDataViewTable } from "@/components/common/listing/organisms/ListingDataViewTable";
import { PlainTextTooltip } from "@/components/common/listing";
import { apiClient, StudioApiError } from "@/lib/apiClient";
import type { SkillResponse, StudioFeedbackRow } from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";
import type { ObservabilityFilters } from "./observability-filter-model";
import { observabilityT } from "./translations";

type FeedbackRow = StudioFeedbackRow & { __rowId?: string };
const PAGE_SIZE = 10;
const FEEDBACK_BATCH_SIZE = 100;
const SEARCHABLE_FEEDBACK_FIELDS: (keyof FeedbackRow)[] = [
  "question",
  "answer",
  "routed_skill_name",
  "correct_skill_name",
  "category",
  "detail",
  "submitted_by_email",
  "submitted_by_user_id",
];

function scalarText(value: unknown): string {
  if (value == null || value === "") return "-";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function textValue(value: unknown): string {
  if (Array.isArray(value)) {
    return value.length ? value.map(scalarText).join(", ") : "-";
  }
  return scalarText(value);
}

function formatDate(value: unknown, timeZone: "UTC" | "PT"): string {
  if (typeof value !== "string") return textValue(value);
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-US", {
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    month: "2-digit",
    timeZone: timeZone === "PT" ? "America/Los_Angeles" : "UTC",
    year: "numeric",
  });
}

function feedbackStatus(row: FeedbackRow) {
  if (row.helpful === true) {
    return {
      label: observabilityT.userFeedback.helpful(),
      severity: "success" as const,
    };
  }
  return {
    label: observabilityT.userFeedback.notHelpful(),
    severity: "error" as const,
  };
}

function matchesFeedbackSearch(row: FeedbackRow, search: string) {
  const needle = search.trim().toLowerCase();
  if (!needle) return true;
  return [
    feedbackStatus(row).label,
    ...SEARCHABLE_FEEDBACK_FIELDS.map((field) => textValue(row[field])),
  ].some((value) => value.toLowerCase().includes(needle));
}

function feedbackSortValue(row: FeedbackRow, columnId: string) {
  switch (columnId) {
    case "feedback":
      return feedbackStatus(row).label;
    case "created_at": {
      const timestamp = new Date(String(row.created_at ?? "")).getTime();
      return Number.isNaN(timestamp) ? 0 : timestamp;
    }
    default:
      return textValue(row[columnId as keyof FeedbackRow]);
  }
}

function FeedbackText({ value }: { value: unknown }) {
  const text = textValue(value);
  return text === "-" ? (
    text
  ) : (
    <PlainTextTooltip
      text={text}
      placement="top"
    >
      {text}
    </PlainTextTooltip>
  );
}

function DateRangeFilter({
  endDate,
  startDate,
  updateFilter,
}: {
  endDate: string;
  startDate: string;
  updateFilter: UpdateFiltersOrValues;
}) {
  const [range, setRange] = useState({ endDate, startDate });
  const dateOnly = (value: string | undefined) => value?.slice(0, 10) ?? "";
  const hasInvalidOrder = Boolean(
    range.startDate && range.endDate && range.startDate > range.endDate,
  );

  return (
    <Box sx={{ display: "grid", gap: 2 }}>
      <DatePicker
        id="feedback-start-date"
        label={observabilityT.filters.startDate()}
        maxDate={range.endDate || undefined}
        onCalendarDateChange={({ value }) =>
          setRange((current) => ({
            ...current,
            startDate: dateOnly(value),
          }))
        }
        onInputChange={(value) =>
          setRange((current) => ({
            ...current,
            startDate: dateOnly(value),
          }))
        }
        timeZone="UTC"
        value={range.startDate}
      />
      <DatePicker
        errorMessage={
          hasInvalidOrder
            ? observabilityT.filters.invalidDateOrder()
            : undefined
        }
        id="feedback-end-date"
        label={observabilityT.filters.endDate()}
        minDate={range.startDate || undefined}
        onCalendarDateChange={({ value }) =>
          setRange((current) => ({
            ...current,
            endDate: dateOnly(value),
          }))
        }
        onInputChange={(value) =>
          setRange((current) => ({
            ...current,
            endDate: dateOnly(value),
          }))
        }
        timeZone="UTC"
        value={range.endDate}
      />
      <Button
        isDisabled={hasInvalidOrder || !range.startDate || !range.endDate}
        label={observabilityT.filters.apply()}
        onClick={() =>
          updateFilter({
            filterId: "date-range",
            value: `${range.startDate}|${range.endDate}`,
          })
        }
        type="submit"
        variant="primary"
      />
    </Box>
  );
}

function filterValue(filters: DataFilter[] | undefined, id: string) {
  return filters?.find((filter) => filter.id === id)?.value;
}

function coworkerName(agent: SkillResponse): string | null {
  return (
    agent.category_display_name?.trim() || agent.category_name?.trim() || null
  );
}

export function FeedbackTab({
  agents,
  filters,
  isAgentsError,
  isAgentsLoading,
}: {
  agents: SkillResponse[];
  filters: ObservabilityFilters;
  isAgentsError: boolean;
  isAgentsLoading: boolean;
}) {
  const {
    access,
    canUsePolicy,
    isLoading: capabilitiesLoading,
    isSuperAdmin,
  } = useCapabilityContext();
  const policy = access?.policies["feedback:read"];
  const assignedNames = useMemo(() => policy?.skillNames ?? [], [policy]);
  const ownedAgentIds = useMemo(
    () => new Set(access?.ownership.skill ?? []),
    [access?.ownership.skill],
  );
  // filterByOwner=false means the backend already returns every skill's feedback to any
  // authorized caller (per GET /api/eval/feedback's RBAC scoping) — assignedNames/ownership
  // only narrow the picker when the policy actually requires it, mirroring
  // capabilities.ts's canEditSkillByScope. Filtering on assignedNames/ownedAgentIds
  // unconditionally would otherwise show an unscoped, non-super-admin caller zero agents.
  const availableAgents = useMemo(
    () =>
      isSuperAdmin || !policy?.filterByOwner
        ? agents
        : agents.filter(
            (agent) =>
              ownedAgentIds.has(agent.skill_id) ||
              assignedNames.includes(agent.skill_name),
          ),
    [agents, assignedNames, isSuperAdmin, ownedAgentIds, policy?.filterByOwner],
  );
  const filteredRowsRef = useRef<FeedbackRow[]>([]);
  const activeExportRef = useRef({
    endDate: filters.endDate,
    startDate: filters.startDate,
    timeZone: filters.timeZone,
  });
  const feedbackCacheRef = useRef<{ key: string; rows: FeedbackRow[] } | null>(
    null,
  );
  const feedbackRequestRef = useRef<{
    key: string;
    promise: Promise<FeedbackRow[]>;
  } | null>(null);
  const [hasRows, setHasRows] = useState(false);
  const [isTruncated, setIsTruncated] = useState(false);
  const [totalRows, setTotalRows] = useState(0);
  const [reloadKey, setReloadKey] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [displayTimeZone, setDisplayTimeZone] = useState<"UTC" | "PT">(
    filters.timeZone,
  );

  const loadFeedback = useCallback(
    async (
      page = 1,
      resultsPerPage = PAGE_SIZE,
      queryFilters = filters,
      feedbackTypes: string[] = [],
      misroutedSkills: string[] = [],
      search = "",
      sort: DataGetDataType["sort"] = [],
    ): Promise<FeedbackRow[]> => {
      if (capabilitiesLoading || isAgentsLoading) return [];
      const selectedNames = availableAgents
        .filter((agent) =>
          queryFilters.selectedAgentIds.includes(agent.skill_id),
        )
        .map((agent) => agent.skill_name);
      if (
        isAgentsError ||
        !selectedNames.length ||
        !queryFilters.startDate ||
        !queryFilters.endDate ||
        queryFilters.startDate > queryFilters.endDate
      ) {
        filteredRowsRef.current = [];
        setHasRows(false);
        setTotalRows(0);
        setIsTruncated(false);
        return [];
      }
      if (!canUsePolicy("feedback:read")) {
        setError(observabilityT.userFeedback.permissionError());
        return [];
      }
      setError(null);
      try {
        const scopedNames = selectedNames;
        if (!scopedNames.length) {
          filteredRowsRef.current = [];
          setHasRows(false);
          setTotalRows(0);
          setIsTruncated(false);
          return [];
        }
        const offset = (Math.max(page, 1) - 1) * resultsPerPage;
        const fetchPage = async (limit: number, pageOffset: number) => {
          const feedbackType =
            feedbackTypes.length === 1
              ? feedbackTypes[0] === "true"
                ? "helpful"
                : "not_helpful"
              : undefined;
          const result = await apiClient.feedback.list({
            start_date: queryFilters.startDate,
            end_date: queryFilters.endDate,
            feedback_type: feedbackType,
            misrouted_skills: misroutedSkills.length
              ? misroutedSkills
              : undefined,
            skills: scopedNames,
            time_zone: queryFilters.timeZone,
            limit,
            offset: pageOffset,
          });
          return {
            hasMore: result.rows.length === limit,
            rows: result.rows,
          };
        };

        const serverQueryKey = JSON.stringify({
          endDate: queryFilters.endDate,
          feedbackTypes,
          misroutedSkills,
          reloadKey,
          scopedNames,
          startDate: queryFilters.startDate,
          timeZone: queryFilters.timeZone,
        });
        let allRowsPromise: Promise<FeedbackRow[]>;
        if (feedbackCacheRef.current?.key === serverQueryKey) {
          allRowsPromise = Promise.resolve(feedbackCacheRef.current.rows);
        } else if (feedbackRequestRef.current?.key === serverQueryKey) {
          allRowsPromise = feedbackRequestRef.current.promise;
        } else {
          allRowsPromise = (async () => {
            const rows: FeedbackRow[] = [];
            let scanOffset = 0;
            let hasMore = true;
            while (hasMore) {
              const pageResult = await fetchPage(
                FEEDBACK_BATCH_SIZE,
                scanOffset,
              );
              rows.push(...pageResult.rows);
              scanOffset += pageResult.rows.length;
              hasMore = pageResult.hasMore && pageResult.rows.length > 0;
            }
            feedbackCacheRef.current = { key: serverQueryKey, rows };
            return rows;
          })();
          feedbackRequestRef.current = {
            key: serverQueryKey,
            promise: allRowsPromise,
          };
          const clearInFlight = () => {
            if (feedbackRequestRef.current?.key === serverQueryKey) {
              feedbackRequestRef.current = null;
            }
          };
          // .then/.catch rather than .finally: .finally() returns a derived promise that
          // rejects whenever the original does, and that derived promise here is never
          // awaited or handled — only allRowsPromise itself is (below, inside the try),
          // so a rejection would otherwise surface as an unhandled rejection in addition
          // to the one legitimately caught there.
          void allRowsPromise.then(clearInFlight, clearInFlight);
        }

        let filteredRows = (await allRowsPromise).filter(
          (row) =>
            (!feedbackTypes.length ||
              feedbackTypes.includes(String(row.helpful))) &&
            (!misroutedSkills.length ||
              misroutedSkills.includes(row.correct_skill_id ?? "")) &&
            matchesFeedbackSearch(row, search),
        );
        const activeSort = sort?.[0];
        if (activeSort) {
          const direction = activeSort.desc ? -1 : 1;
          filteredRows = [...filteredRows].sort((left, right) => {
            const leftValue = feedbackSortValue(left, activeSort.id);
            const rightValue = feedbackSortValue(right, activeSort.id);
            return (
              (typeof leftValue === "number" && typeof rightValue === "number"
                ? leftValue - rightValue
                : String(leftValue).localeCompare(
                    String(rightValue),
                    undefined,
                    { sensitivity: "base" },
                  )) * direction
            );
          });
        }
        const nextRows = filteredRows.slice(offset, offset + resultsPerPage);
        filteredRowsRef.current = filteredRows;
        activeExportRef.current = {
          endDate: queryFilters.endDate,
          startDate: queryFilters.startDate,
          timeZone: queryFilters.timeZone,
        };
        setHasRows(filteredRows.length > 0);
        setIsTruncated(offset + resultsPerPage < filteredRows.length);
        setTotalRows(filteredRows.length);
        return nextRows.map((row, index) => ({
          ...row,
          // feedback_id first: studio_feedback is append-only, so message_id is not
          // unique (resubmitting feedback on the same message inserts another row) —
          // keying on it would collide and let React reuse/misrender rows.
          __rowId: textValue(
            row.feedback_id ?? row.message_id ?? offset + index,
          ),
        }));
      } catch (loadError) {
        filteredRowsRef.current = [];
        setHasRows(false);
        setTotalRows(0);
        setIsTruncated(false);
        setError(
          loadError instanceof StudioApiError
            ? loadError.detail
            : loadError instanceof Error
              ? loadError.message
              : observabilityT.userFeedback.loadError(),
        );
        return [];
      }
    },
    [
      availableAgents,
      canUsePolicy,
      capabilitiesLoading,
      filters,
      isAgentsError,
      isAgentsLoading,
      reloadKey,
    ],
  );

  const getData = useCallback(
    ({
      filters: activeFilters,
      page,
      resultsPerPage,
      search,
      sort,
    }: DataGetDataType) => {
      const coworkerValue = filterValue(activeFilters, "coworkers");
      const selectedCoworkers = Array.isArray(coworkerValue)
        ? coworkerValue.map((value) =>
            typeof value === "string" ? value : value.value,
          )
        : [];
      const agentsForCoworkers = selectedCoworkers.length
        ? availableAgents.filter((agent) => {
            const name = coworkerName(agent);
            return name ? selectedCoworkers.includes(name) : false;
          })
        : availableAgents;
      const routedSkillsValue = filterValue(activeFilters, "routed-skills");
      const selectedAgentIds = Array.isArray(routedSkillsValue)
        ? routedSkillsValue
            .map((value) => (typeof value === "string" ? value : value.value))
            .filter((skillId) =>
              agentsForCoworkers.some((agent) => agent.skill_id === skillId),
            )
        : agentsForCoworkers.map((agent) => agent.skill_id);
      const dateValue = filterValue(activeFilters, "date-range");
      const [startDate, endDate] =
        typeof dateValue === "string"
          ? dateValue.split("|")
          : [filters.startDate, filters.endDate];
      const timeZoneValue = filterValue(activeFilters, "time-zone");
      const timeZone = timeZoneValue === "PT" ? "PT" : "UTC";
      const feedbackTypeValue = filterValue(activeFilters, "feedback-type");
      const feedbackTypes = Array.isArray(feedbackTypeValue)
        ? feedbackTypeValue.map((value) =>
            typeof value === "string" ? value : value.value,
          )
        : [];
      const misroutedSkillsValue = filterValue(
        activeFilters,
        "misrouted-skills",
      );
      const misroutedSkills = Array.isArray(misroutedSkillsValue)
        ? misroutedSkillsValue.map((value) =>
            typeof value === "string" ? value : value.value,
          )
        : [];
      setDisplayTimeZone((current) =>
        current === timeZone ? current : timeZone,
      );

      const currentPage = Math.max(page ?? 1, 1);
      const pageSize = resultsPerPage ?? PAGE_SIZE;
      return loadFeedback(
        currentPage,
        pageSize,
        { endDate, selectedAgentIds, startDate, timeZone },
        feedbackTypes,
        misroutedSkills,
        search,
        sort,
      );
    },
    [availableAgents, filters.endDate, filters.startDate, loadFeedback],
  );

  const feedbackFilters = useMemo<DataFilter[]>(() => {
    const coworkers = Array.from(
      new Set(
        availableAgents
          .map(coworkerName)
          .filter((name): name is string => Boolean(name)),
      ),
    ).sort((left, right) => left.localeCompare(right));

    return [
      {
        id: "coworkers",
        label: observabilityT.filters.coworkers(),
        options: coworkers.map((coworker) => ({
          label: coworker,
          value: coworker,
        })),
        variant: "multi-select",
      },
      {
        id: "feedback-type",
        label: observabilityT.filters.feedbackType(),
        options: [
          {
            label: observabilityT.userFeedback.helpful(),
            value: "true",
          },
          {
            label: observabilityT.userFeedback.notHelpful(),
            value: "false",
          },
        ],
        variant: "multi-select",
      },
      {
        id: "misrouted-skills",
        label: observabilityT.filters.misroutedSkills(),
        options: availableAgents.map((agent) => ({
          label: agent.skill_name,
          value: agent.skill_id,
        })),
        variant: "multi-select",
      },
      {
        id: "routed-skills",
        label: observabilityT.filters.agents(),
        options: availableAgents.map((agent) => ({
          label: agent.skill_name,
          value: agent.skill_id,
        })),
        variant: "multi-select",
      },
      {
        id: "date-range",
        label: observabilityT.filters.dateRange(),
        value: `${filters.startDate}|${filters.endDate}`,
        render: (updateFilter) => (
          <DateRangeFilter
            endDate={filters.endDate}
            startDate={filters.startDate}
            updateFilter={updateFilter}
          />
        ),
      },
      {
        id: "time-zone",
        label: observabilityT.filters.timeZone(),
        options: [
          { label: observabilityT.filters.utc(), value: "UTC" },
          {
            label: observabilityT.filters.pacificTime(),
            value: "PT",
          },
        ],
        value: filters.timeZone,
        variant: "select",
      },
    ];
  }, [availableAgents, filters]);

  const downloadFeedback = useCallback(() => {
    const rows = filteredRowsRef.current;
    if (!rows.length) return;
    const { endDate, startDate, timeZone } = activeExportRef.current;
    const csvColumns = [
      {
        header: observabilityT.userFeedback.columns.question(),
        value: (row: FeedbackRow) => row.question,
      },
      {
        header: observabilityT.userFeedback.columns.feedback(),
        value: (row: FeedbackRow) => feedbackStatus(row).label,
      },
      {
        header: observabilityT.userFeedback.columns.reason(),
        value: (row: FeedbackRow) => row.category,
      },
      {
        header: observabilityT.userFeedback.columns.comment(),
        value: (row: FeedbackRow) => row.detail,
      },
      {
        header: observabilityT.userFeedback.columns.misroutedSkill(),
        value: (row: FeedbackRow) => row.correct_skill_name,
      },
      {
        header: observabilityT.userFeedback.columns.routedSkill(),
        value: (row: FeedbackRow) => row.routed_skill_name,
      },
      {
        header: observabilityT.userFeedback.columns.agentName(),
        value: (row: FeedbackRow) => row.routed_skill_name,
      },
      {
        header: observabilityT.userFeedback.columns.userId(),
        value: (row: FeedbackRow) => row.submitted_by_user_id,
      },
      {
        header: observabilityT.userFeedback.columns.userEmail(),
        value: (row: FeedbackRow) => row.submitted_by_email,
      },
      {
        header: observabilityT.userFeedback.columns.created(),
        value: (row: FeedbackRow) => formatDate(row.created_at, timeZone),
      },
      {
        header: observabilityT.userFeedback.columns.feedbackId(),
        value: (row: FeedbackRow) => row.feedback_id,
      },
      {
        header: observabilityT.userFeedback.columns.threadId(),
        value: (row: FeedbackRow) => row.thread_id,
      },
      {
        header: observabilityT.userFeedback.columns.messageId(),
        value: (row: FeedbackRow) => row.message_id,
      },
      {
        header: observabilityT.userFeedback.columns.answer(),
        value: (row: FeedbackRow) => row.answer,
      },
      {
        header: observabilityT.userFeedback.columns.updatedAt(),
        value: (row: FeedbackRow) => formatDate(row.updated_at, timeZone),
      },
      {
        header: observabilityT.userFeedback.columns.sourceDocs(),
        value: (row: FeedbackRow) => row.source_docs,
      },
      {
        header: observabilityT.userFeedback.columns.runId(),
        value: (row: FeedbackRow) => row.run_id,
      },
      {
        header: observabilityT.userFeedback.columns.channel(),
        value: (row: FeedbackRow) => row.channel,
      },
    ];
    const escape = (value: unknown) => {
      const raw = textValue(value);
      const safe = /^[=+\-@]/.test(raw) ? `'${raw}` : raw;
      return /[",\n]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
    };
    const csv = [
      csvColumns.map((column) => escape(column.header)).join(","),
      ...rows.map((row) =>
        csvColumns.map((column) => escape(column.value(row))).join(","),
      ),
    ].join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `feedback-${startDate}-to-${endDate}.csv`;
    anchor.click();
    URL.revokeObjectURL(url);
  }, []);

  const columns = useMemo(
    () => [
      {
        accessorKey: "question",
        header: observabilityT.userFeedback.columns.question(),
        size: 300,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.question} />
        ),
      },
      {
        accessorKey: "feedback",
        header: observabilityT.userFeedback.columns.feedback(),
        size: 180,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => {
          const status = feedbackStatus(row.original);
          return (
            <Status
              {...status}
              variant="pill"
            />
          );
        },
      },
      {
        accessorKey: "category",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.reason(),
        size: 180,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.category} />
        ),
      },
      {
        accessorKey: "detail",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.comment(),
        size: 260,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.detail} />
        ),
      },
      {
        accessorKey: "correct_skill_name",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.misroutedSkill(),
        size: 220,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.correct_skill_name} />
        ),
      },
      {
        accessorKey: "routed_skill_name",
        header: observabilityT.userFeedback.columns.routedSkill(),
        size: 220,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.routed_skill_name} />
        ),
      },
      {
        id: "agent_name",
        accessorFn: (row: FeedbackRow) => row.routed_skill_name,
        enableSorting: false,
        header: observabilityT.userFeedback.columns.agentName(),
        size: 220,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.routed_skill_name} />
        ),
      },
      {
        accessorKey: "submitted_by_user_id",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.userId(),
        size: 220,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.submitted_by_user_id} />
        ),
      },
      {
        accessorKey: "submitted_by_email",
        header: observabilityT.userFeedback.columns.userEmail(),
        size: 220,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.submitted_by_email} />
        ),
      },
      {
        accessorKey: "created_at",
        header: observabilityT.userFeedback.columns.created(),
        size: 190,
        Cell: ({ row }: { row: { original: FeedbackRow } }) =>
          formatDate(row.original.created_at, displayTimeZone),
      },
      {
        accessorKey: "feedback_id",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.feedbackId(),
        size: 220,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.feedback_id} />
        ),
      },
      {
        accessorKey: "thread_id",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.threadId(),
        size: 220,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.thread_id} />
        ),
      },
      {
        accessorKey: "message_id",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.messageId(),
        size: 220,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.message_id} />
        ),
      },
      {
        accessorKey: "answer",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.answer(),
        size: 320,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.answer} />
        ),
      },
      {
        accessorKey: "updated_at",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.updatedAt(),
        size: 190,
        Cell: ({ row }: { row: { original: FeedbackRow } }) =>
          formatDate(row.original.updated_at, displayTimeZone),
      },
      {
        accessorKey: "source_docs",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.sourceDocs(),
        size: 300,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.source_docs} />
        ),
      },
      {
        accessorKey: "run_id",
        enableSorting: false,
        header: observabilityT.userFeedback.columns.runId(),
        size: 220,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.run_id} />
        ),
      },
      {
        accessorKey: "channel",
        enableSorting: true,
        header: observabilityT.userFeedback.columns.channel(),
        size: 130,
        Cell: ({ row }: { row: { original: FeedbackRow } }) => (
          <FeedbackText value={row.original.channel} />
        ),
      },
    ],
    [displayTimeZone],
  );

  return (
    <Box
      component="section"
      aria-labelledby="user-feedback-heading"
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
              setReloadKey((key) => key + 1);
            }}
          />
        </Box>
      ) : null}
      <ListingDataViewFrame
        sx={{
          "& > div > *": { padding: 2 },
          "& > [data-se='feedback-list-header'] > *": {
            borderBlockStartWidth: 0,
            padding: 0,
          },
        }}
      >
        <Box
          testId="feedback-list-header"
          sx={{
            alignItems: "center",
            display: "flex",
            flexWrap: "wrap",
            gap: 2,
            justifyContent: "space-between",
            px: 3,
            py: 2,
          }}
        >
          <Box sx={{ alignItems: "center", display: "flex", gap: 1 }}>
            <Heading4 id="user-feedback-heading">
              {observabilityT.userFeedback.title(totalRows)}
            </Heading4>
            <Box
              sx={{
                alignItems: "center",
                display: "inline-flex",
                transform: "translateY(-2px)",
              }}
            >
              <IconWithTooltip
                placement="top"
                tooltipText={observabilityT.userFeedback.visibilityTooltip()}
              />
            </Box>
          </Box>
          <Box
            sx={{
              alignItems: "center",
              display: "flex",
              flexShrink: 0,
              flexWrap: "wrap",
              gap: 2,
            }}
          >
            <Button
              isDisabled={!hasRows}
              label={observabilityT.userFeedback.download()}
              onClick={downloadFeedback}
              startIcon={<DownloadIcon />}
              variant="secondary"
            />
          </Box>
        </Box>
        <ListingDataViewTable<FeedbackRow>
          filters={feedbackFilters}
          getData={getData}
          getRowId={(row) => String(row.__rowId)}
          hasFilters
          hasPagination
          hasSearch
          isLoading={capabilitiesLoading || isAgentsLoading ? true : undefined}
          isPaginationMoreDisabled={!isTruncated}
          key={`${reloadKey}:${agents.length}:${filters.selectedAgentIds.length}`}
          noResultsPlaceholder={
            <Paragraph>{observabilityT.userFeedback.empty()}</Paragraph>
          }
          resultsPerPage={PAGE_SIZE}
          searchFieldLabel={observabilityT.common.search()}
          tableLayoutOptions={{ columns, hasSorting: true }}
          totalRows={totalRows}
        />
      </ListingDataViewFrame>
    </Box>
  );
}
