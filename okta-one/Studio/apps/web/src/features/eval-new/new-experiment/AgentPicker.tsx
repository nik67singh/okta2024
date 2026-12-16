"use client";

import { DismissibleCallout } from "@/components/common/feedback";
import { useCallback, useMemo, useState } from "react";
import {
  Box,
  Button,
  Checkbox,
  Link,
  Paragraph,
  Tag,
} from "@okta/odyssey-react-mui";
import {
  DataFilters,
  type DataGetDataType,
  type DataFilter,
} from "@okta/odyssey-react-mui/labs";
import { SubtitleDrawer } from "@/components/common/details-drawer/SubtitleDrawer";
import { ResourceStatus } from "@/components/common/status";
import { ListingDataViewTable } from "@/components/common/listing/organisms/ListingDataViewTable";
import { apiClient, type SkillResponse } from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";
import { MINE_FILTER_VALUE } from "@/features/eval-new/shared/filter-values";
import { deactivatedSkillIds, isDeactivatedSkill } from "@/types/studio-status";
import {
  getSkillStatusFilterOptions,
  parseSkillStatus,
} from "@/features/skills/skill-status";
import {
  categoryOf,
  statusOf,
  statusLabel,
  filterAgents,
} from "./agent-picker-utils";
import {
  counterpartAgents,
  toSelectedAgent,
  type SelectedAgent,
} from "./agent-selection-utils";
import { expertAgentsTranslations as agentsText } from "@/features/skills/components/skills-dashboard-new/translations";
import { newExperimentText as text } from "./translations";
import { agentPickerStyles as styles } from "./AgentPicker.styles";
import { formatDateTime, getDateTime } from "@/lib/format-date-time";

export type AgentSelection = {
  agents: SelectedAgent[];
  allActive: boolean;
};
type Props = {
  selection: AgentSelection;
  onConfirm: (selection: AgentSelection) => void;
  onClose: () => void;
};
const EMPTY_AGENTS: SkillResponse[] = [];

export function AgentPicker({ selection, onConfirm, onClose }: Props) {
  const query = apiClient.skills.useList();
  const { owns } = useCapabilityContext();
  // Deactivated agents are retired and cannot be evaluated (BTGAI-3776).
  const agents = useMemo(
    () =>
      query.data?.filter((agent) => !isDeactivatedSkill(agent)) ?? EMPTY_AGENTS,
    [query.data],
  );
  const [selected, setSelected] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(selection.agents.map((agent) => [agent.skill_id, true])),
  );
  const [allActive, setAllActive] = useState(selection.allActive);
  // all_active makes the server ignore skill_ids, so any manual change must leave that mode
  // or it would be silently discarded on submit (BTGAI-3751).
  const updateSelected = (update: (next: Record<string, boolean>) => void) => {
    setAllActive(false);
    setSelected((current) => {
      const next = { ...current };
      update(next);
      return next;
    });
  };
  const [showAll, setShowAll] = useState(false);
  const [totalRows, setTotalRows] = useState(agents.length);
  const [search, setSearch] = useState("");
  const [activeFilters, setActiveFilters] = useState<DataFilter[]>([]);
  const matchingAgents = useMemo(
    () =>
      filterAgents(agents, { search, filters: activeFilters }, (agent) =>
        owns("skill", agent.skill_id),
      ),
    [agents, search, activeFilters, owns],
  );
  const selectedMatches = matchingAgents.filter(
    (agent) => selected[agent.skill_id],
  ).length;
  const allMatchingSelected =
    matchingAgents.length > 0 && selectedMatches === matchingAgents.length;
  // A selection seeded from an earlier run can name an agent that has since been deactivated.
  // The table hides it, so it must not stay selected and be submitted. Agents the loaded list
  // does not mention are kept.
  const deactivatedIds = useMemo(
    () =>
      deactivatedSkillIds(
        query.data,
        selection.agents.map((agent) => agent.skill_id),
      ),
    [query.data, selection.agents],
  );
  const selectedAgents = useMemo(() => {
    const known = new Map<string, SelectedAgent>(
      selection.agents.map((agent) => [agent.skill_id, agent]),
    );
    agents.forEach((agent) =>
      known.set(agent.skill_id, toSelectedAgent(agent)),
    );
    return [...known.values()].filter(
      (agent) =>
        selected[agent.skill_id] && !deactivatedIds.has(agent.skill_id),
    );
  }, [agents, selection.agents, selected, deactivatedIds]);
  // Information only: the user may still tick a counterpart, the run just leaves it out. With
  // "All active" ticking a live agent off does not take it out of the pool (the server adds every
  // active agent), so the note must describe the active agents plus the ticked ones.
  const counterparts = useMemo(() => {
    if (!allActive) return counterpartAgents(selectedAgents, agents);
    const pool = [
      ...agents.filter((agent) => parseSkillStatus(agent) === "active"),
      ...selectedAgents,
    ];
    return counterpartAgents(pool, agents);
  }, [allActive, selectedAgents, agents]);
  const getData = useCallback(
    async (params: DataGetDataType) => {
      const matching = [...matchingAgents];
      const activeSort = params.sort?.[0];
      if (activeSort) {
        matching.sort((first, second) => {
          const comparison =
            activeSort.id === "updated_at"
              ? (getDateTime(first.updated_at) ?? 0) -
                (getDateTime(second.updated_at) ?? 0)
              : String(
                  first[activeSort.id as keyof SkillResponse] ?? "",
                ).localeCompare(
                  String(second[activeSort.id as keyof SkillResponse] ?? ""),
                );
          return activeSort.desc ? -comparison : comparison;
        });
      }
      await Promise.resolve();
      setTotalRows(matching.length);
      const size = params.resultsPerPage ?? 10;
      return matching.slice(
        ((params.page ?? 1) - 1) * size,
        (params.page ?? 1) * size,
      );
    },
    [matchingAgents],
  );
  const filters = useMemo<DataFilter[]>(
    () => [
      {
        id: "status",
        label: agentsText.columns.status(),
        variant: "multi-select",
        options: getSkillStatusFilterOptions(["active", "draft", "pending"]),
      },
      {
        id: "category",
        label: agentsText.columns.category(),
        variant: "multi-select",
        options: [...new Set(agents.map(categoryOf))]
          .sort()
          .map((value) => ({ value, label: value })),
      },
      {
        id: "owner",
        label: agentsText.filters.ownership(),
        variant: "select",
        options: [
          { value: MINE_FILTER_VALUE, label: agentsText.filters.mine() },
        ],
      },
    ],
    [agents],
  );
  const columns = useMemo(
    () => [
      {
        accessorKey: "skill_name",
        header: agentsText.columns.name(),
        size: 300,
        grow: 1,
        Cell: ({ row }: { row: { original: SkillResponse } }) => (
          <Link
            href={`/coworker-skills/${encodeURIComponent(row.original.skill_id)}`}
            target="_blank"
            rel="noopener noreferrer"
          >
            {row.original.skill_name}
          </Link>
        ),
      },
      {
        accessorKey: "status",
        header: agentsText.columns.status(),
        size: 140,
        Cell: ({ row }: { row: { original: SkillResponse } }) => (
          <ResourceStatus
            label={statusLabel(statusOf(row.original))}
            status={statusOf(row.original)}
          />
        ),
      },
      {
        accessorFn: categoryOf,
        id: "category",
        header: agentsText.columns.category(),
        size: 180,
        Cell: ({ row }: { row: { original: SkillResponse } }) =>
          categoryOf(row.original) || agentsText.common.categoryPlaceholder(),
      },
      {
        accessorKey: "updated_at",
        header: agentsText.columns.lastEditTime(),
        size: 180,
        Cell: ({ row }: { row: { original: SkillResponse } }) =>
          formatDateTime(
            row.original.updated_at,
            agentsText.common.notAvailable(),
          ),
      },
    ],
    [],
  );
  return (
    <SubtitleDrawer
      isOpen
      onClose={onClose}
      title={text.picker.title()}
      subtitle={text.picker.description()}
      ariaLabel={text.picker.close()}
      width="min(1100px, 96vw)"
      hasDividers
      secondaryCallToActionComponent={
        <Button
          label={text.cancel()}
          variant="floating"
          onClick={onClose}
        />
      }
      primaryCallToActionComponent={
        <Button
          label={text.picker.confirm()}
          variant="primary"
          isDisabled={
            (!allActive && !selectedAgents.length) ||
            query.isPending ||
            query.isError
          }
          onClick={() => onConfirm({ agents: selectedAgents, allActive })}
        />
      }
    >
      <Box sx={styles.content}>
        <Box sx={styles.routing}>
          <Checkbox
            label={text.picker.allActive()}
            hint={text.picker.routingHint()}
            isChecked={allActive}
            isDisabled={query.isPending}
            onChange={(_, checked) => {
              setAllActive(checked);
              // Mirror the server, which runs all_active as every active agent plus the agents
              // already chosen. Keeping the picks matters: the agent a dataset tests is often
              // not live yet, and dropping it would test the dataset without it (BTGAI-4228).
              if (checked)
                setSelected((current) => {
                  const next = { ...current };
                  agents
                    .filter((agent) => parseSkillStatus(agent) === "active")
                    .forEach((agent) => (next[agent.skill_id] = true));
                  return next;
                });
            }}
          />
        </Box>
        {selectedAgents.length > 0 && (
          <section
            id="selected-agents"
            aria-label={text.picker.selected(selectedAgents.length)}
          >
            <Box sx={styles.selected}>
              <Paragraph>
                {text.picker.selected(selectedAgents.length)}
              </Paragraph>
              <Box sx={styles.tags}>
                {(showAll ? selectedAgents : selectedAgents.slice(0, 5)).map(
                  (agent) => (
                    <Tag
                      key={agent.skill_id}
                      label={
                        agent.category
                          ? text.picker.selectedAgent(
                              agent.skill_name,
                              agent.category,
                            )
                          : agent.skill_name
                      }
                      onRemove={() =>
                        updateSelected((next) => {
                          delete next[agent.skill_id];
                        })
                      }
                    />
                  ),
                )}
              </Box>
              {selectedAgents.length > 5 && (
                <Link
                  href="#selected-agents"
                  onClick={(event) => {
                    event.preventDefault();
                    setShowAll((value) => !value);
                  }}
                >
                  {showAll ? text.picker.showLess() : text.picker.viewAll()}
                </Link>
              )}
            </Box>
          </section>
        )}
        {counterparts.length > 0 && (
          <DismissibleCallout
            severity="info"
            role="status"
            text={text.picker.counterparts(
              counterparts.map((agent) => agent.skill_name),
            )}
          />
        )}
        {query.isError ? (
          <>
            <DismissibleCallout
              severity="error"
              text={text.picker.error()}
            />
            <Button
              label={agentsText.drawer.retry()}
              variant="secondary"
              isDisabled={query.isFetching}
              onClick={() => void query.refetch()}
            />
          </>
        ) : (
          <>
            <DataFilters
              filters={filters}
              onChangeFilters={setActiveFilters}
              onChangeSearch={setSearch}
              searchDelayTime={300}
              searchFieldLabel={agentsText.page.searchLabel()}
            />
            <ListingDataViewTable<SkillResponse>
              isLoading={query.isPending}
              getData={getData}
              getRowId={(row) => row.skill_id}
              hasPagination
              resultsPerPage={10}
              totalRows={totalRows}
              isEmpty={!query.isPending && agents.length === 0}
              isNoResults={
                !query.isPending && agents.length > 0 && totalRows === 0
              }
              emptyPlaceholder={
                <Paragraph>{agentsText.page.emptyTitle()}</Paragraph>
              }
              noResultsPlaceholder={
                <Paragraph>{agentsText.page.noResultsTitle()}</Paragraph>
              }
              tableLayoutOptions={{
                columns: [
                  {
                    id: "mrt-row-select",
                    header: text.selectAgents(),
                    size: 48,
                    minSize: 48,
                    maxSize: 48,
                    enableResizing: false,
                    enableSorting: false,
                    Header: () => (
                      <Checkbox
                        ariaLabel={text.selectAgents()}
                        isDisabled={
                          query.isPending || matchingAgents.length === 0
                        }
                        isChecked={allMatchingSelected}
                        isIndeterminate={
                          selectedMatches > 0 && !allMatchingSelected
                        }
                        onChange={(_, checked) =>
                          updateSelected((next) => {
                            matchingAgents.forEach((agent) => {
                              if (checked) next[agent.skill_id] = true;
                              else delete next[agent.skill_id];
                            });
                          })
                        }
                      />
                    ),
                    Cell: ({ row }: { row: { original: SkillResponse } }) => (
                      <Checkbox
                        ariaLabel={row.original.skill_name}
                        isChecked={Boolean(selected[row.original.skill_id])}
                        onChange={(_, checked) =>
                          updateSelected((next) => {
                            if (checked) next[row.original.skill_id] = true;
                            else delete next[row.original.skill_id];
                          })
                        }
                      />
                    ),
                  },
                  ...columns,
                ],
                hasSorting: true,
                hasColumnResizing: true,
              }}
            />
          </>
        )}
      </Box>
    </SubtitleDrawer>
  );
}
