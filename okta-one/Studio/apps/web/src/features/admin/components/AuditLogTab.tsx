"use client";

import { useMemo, useState, type FormEvent } from "react";
import {
  Box,
  Button,
  DatePicker,
  Select,
  TextField,
} from "@okta/odyssey-react-mui";
import type { ListingColumn } from "@/components/common/listing";
import { ListingTableSection } from "@/components/common/listing/organisms/ListingTableSection";
import {
  apiClient,
  type ListSkillAuditLogApiSkillsAuditLogGetParams,
  type SkillAuditLogEntry,
} from "@/lib/apiClient";
import {
  AUDIT_LOG_ACTIONS,
  describeAuditChanges,
  getAuditActionLabel,
} from "../audit-log-format";
import { adminTranslations as t } from "../translations";
import { adminStyles as styles } from "../styles";

type AuditLogFilters = {
  action: string;
  changedBy: string;
  fromDate: string;
  skillId: string;
  toDate: string;
};

const EMPTY_FILTERS: AuditLogFilters = {
  action: "",
  changedBy: "",
  fromDate: "",
  skillId: "",
  toDate: "",
};

// A partially typed or invalid date is dropped rather than sent as a malformed timestamp.
function dateOnly(value: string | undefined) {
  const date = value?.slice(0, 10) ?? "";
  return /^\d{4}-\d{2}-\d{2}$/.test(date) &&
    !Number.isNaN(Date.parse(`${date}T00:00:00Z`))
    ? date
    : "";
}

// The API's `to` is exclusive, so a picked end date becomes the start of the next UTC day.
function nextUtcDay(date: string) {
  const next = new Date(`${date}T00:00:00Z`);
  next.setUTCDate(next.getUTCDate() + 1);
  return next.toISOString();
}

function toQueryParams(
  filters: AuditLogFilters,
): Omit<ListSkillAuditLogApiSkillsAuditLogGetParams, "before"> {
  return {
    ...(filters.skillId ? { skill_id: filters.skillId } : {}),
    ...(filters.action ? { action: filters.action } : {}),
    ...(filters.changedBy.trim()
      ? { changed_by: filters.changedBy.trim().toLowerCase() }
      : {}),
    ...(filters.fromDate ? { from: `${filters.fromDate}T00:00:00Z` } : {}),
    ...(filters.toDate ? { to: nextUtcDay(filters.toDate) } : {}),
  };
}

/** Read-only change history of coworker skills, newest first. */
export function AuditLogTab() {
  const skillsQuery = apiClient.skills.useList();

  // Edits stay in the draft until Apply, so typing an email does not fire a query per key.
  const [draft, setDraft] = useState<AuditLogFilters>(EMPTY_FILTERS);
  const [applied, setApplied] = useState<AuditLogFilters>(EMPTY_FILTERS);
  const hasInvalidOrder = Boolean(
    draft.fromDate && draft.toDate && draft.fromDate > draft.toDate,
  );

  const auditQuery = apiClient.skills.useAuditLog(toQueryParams(applied));
  const entries = useMemo(
    () => auditQuery.data?.pages.flatMap((page) => page.items) ?? [],
    [auditQuery.data],
  );

  // The skills list omits deleted skills, so skills seen in loaded audit rows are added to stay filterable.
  const skills = useMemo(() => {
    const byId = new Map<string, string>();
    for (const entry of entries) {
      byId.set(entry.skill_id, entry.skill_name ?? entry.skill_id);
    }
    for (const skill of skillsQuery.data ?? []) {
      byId.set(skill.skill_id, skill.skill_name);
    }
    return [...byId]
      .map(([skill_id, skill_name]) => ({ skill_id, skill_name }))
      .sort((a, b) => a.skill_name.localeCompare(b.skill_name));
  }, [entries, skillsQuery.data]);

  const submitFilters = (event: FormEvent) => {
    event.preventDefault();
    if (hasInvalidOrder) return;
    setApplied(draft);
  };

  const clearFilters = () => {
    setDraft(EMPTY_FILTERS);
    setApplied(EMPTY_FILTERS);
  };

  const columns = useMemo<ListingColumn<SkillAuditLogEntry>[]>(
    () => [
      {
        accessor: (entry) => entry.changed_at,
        header: t.auditLog.columns.changedAt(),
        id: "changedAt",
        grow: false,
        minSize: 190,
        renderCell: (entry) => new Date(entry.changed_at).toLocaleString(),
        sortValue: (entry) => new Date(entry.changed_at).getTime(),
      },
      {
        accessor: (entry) => entry.skill_name ?? entry.skill_id,
        header: t.auditLog.columns.agent(),
        id: "agent",
        grow: 1,
        minSize: 180,
      },
      {
        accessor: (entry) => getAuditActionLabel(entry.action, entry.changes),
        header: t.auditLog.columns.action(),
        id: "action",
        grow: false,
        minSize: 160,
      },
      {
        accessor: (entry) => entry.changed_by,
        header: t.auditLog.columns.changedBy(),
        id: "changedBy",
        grow: 1,
        minSize: 200,
      },
      {
        enableSorting: false,
        hasTextWrapping: true,
        header: t.auditLog.columns.changes(),
        id: "changes",
        grow: 2,
        minSize: 260,
        renderCell: (entry) => {
          const lines = describeAuditChanges(entry.changes);
          if (!lines.length) return t.common.notAvailable();
          return (
            <Box
              component="ul"
              sx={styles.changesList}
            >
              {lines.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </Box>
          );
        },
      },
    ],
    [],
  );

  return (
    <>
      <form
        aria-label={t.auditLog.title()}
        noValidate
        onSubmit={submitFilters}
      >
        <Box sx={styles.filterRow}>
          <Select
            hasMultipleChoices={false}
            label={t.auditLog.filters.agent()}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                skillId: String(event.target.value ?? ""),
              }))
            }
            options={[
              { text: t.auditLog.filters.all(), value: "" },
              ...skills.map((skill) => ({
                text: skill.skill_name,
                value: skill.skill_id,
              })),
            ]}
            value={draft.skillId}
          />
          <Select
            hasMultipleChoices={false}
            label={t.auditLog.filters.action()}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                action: String(event.target.value ?? ""),
              }))
            }
            options={[
              { text: t.auditLog.filters.all(), value: "" },
              ...AUDIT_LOG_ACTIONS.map((action) => ({
                text: getAuditActionLabel(action),
                value: action,
              })),
            ]}
            value={draft.action}
          />
          <TextField
            label={t.auditLog.filters.changedBy()}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                changedBy: event.target.value,
              }))
            }
            type="email"
            value={draft.changedBy}
          />
          <DatePicker
            id="audit-log-from-date"
            label={t.auditLog.filters.fromDate()}
            maxDate={draft.toDate || undefined}
            onCalendarDateChange={({ value }) =>
              setDraft((current) => ({ ...current, fromDate: dateOnly(value) }))
            }
            onInputChange={(value) =>
              setDraft((current) => ({ ...current, fromDate: dateOnly(value) }))
            }
            timeZone="UTC"
            value={draft.fromDate}
          />
          <DatePicker
            errorMessage={
              hasInvalidOrder
                ? t.auditLog.filters.invalidDateOrder()
                : undefined
            }
            id="audit-log-to-date"
            label={t.auditLog.filters.toDate()}
            minDate={draft.fromDate || undefined}
            onCalendarDateChange={({ value }) =>
              setDraft((current) => ({ ...current, toDate: dateOnly(value) }))
            }
            onInputChange={(value) =>
              setDraft((current) => ({ ...current, toDate: dateOnly(value) }))
            }
            timeZone="UTC"
            value={draft.toDate}
          />
          <Button
            isDisabled={hasInvalidOrder}
            label={t.auditLog.filters.apply()}
            type="submit"
            variant="primary"
          />
          <Button
            label={t.auditLog.filters.clear()}
            onClick={clearFilters}
            variant="secondary"
          />
        </Box>
      </form>
      <ListingTableSection<SkillAuditLogEntry, SkillAuditLogEntry[]>
        config={{
          columns,
          density: "comfortable",
          emptyState: {
            description: t.auditLog.emptyDescription(),
            title: t.auditLog.emptyTitle(),
          },
          errorState: {
            description: t.common.loadError(),
            title: t.auditLog.title(),
          },
          getRowId: (entry) => String(entry.audit_id),
          source: {
            selectRows: (data) => data,
            type: "query",
            useList: () => ({
              data: entries,
              error: auditQuery.error,
              isError: auditQuery.isError,
              isFetching: auditQuery.isFetching,
              isLoading: auditQuery.isLoading,
              refetch: auditQuery.refetch,
            }),
          },
        }}
      />
      {auditQuery.hasNextPage ? (
        <Box sx={styles.inlineForm}>
          <Button
            isDisabled={auditQuery.isFetchingNextPage}
            label={t.auditLog.loadMore()}
            onClick={() => void auditQuery.fetchNextPage()}
            variant="secondary"
          />
        </Box>
      ) : null}
    </>
  );
}
