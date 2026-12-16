"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  Box,
  Button,
  Drawer,
  Link,
  Subordinate,
  Tag,
  TagList,
} from "@okta/odyssey-react-mui";

import { ListingTableSection } from "@/components/common/listing/organisms/ListingTableSection";
import { ResourceStatus } from "@/components/common/status";
import type {
  ListingColumn,
  ListingFilter,
  ListingRowSelectionState,
} from "@/components/common/listing";
import { apiClient, type SkillResponse } from "@/lib/apiClient";
import {
  SKILL_LISTING_STATUS_FILTER_VALUES,
  deactivatedSkillIds,
  isDeactivatedSkill,
} from "@/types/studio-status";
import { expertAgentsTranslations } from "@/features/skills/components/skills-dashboard-new/translations";
import { SkillOwnerCell } from "@/features/skills/components/SkillOwnerCell";
import { getOwnerSummary } from "@/features/skills/components/skill-owners";
import {
  getSkillStatusFilterOptions,
  getSkillStatusLabel as getStatusLabel,
} from "@/features/skills/skill-status";
import { translate } from "@/locales/translator";
import { formatDateTime, getDateTime } from "@/lib/format-date-time";
import { useCapabilityContext } from "@/providers/Capability";
import { MINE_FILTER_VALUE } from "@/features/eval-new/shared/filter-values";

const SELECT_AGENTS_DRAWER_TEST_ID = "select-agents-drawer";
const SELECT_AGENTS_DRAWER_WIDTH = "60vw";
// Odyssey's medium Tag is 32px tall and TagList's Stack spacing (2 => 16px)
// separates rows, so two rows measure 32 * 2 + 16 = 80px.
const SELECTED_AGENTS_TAG_HEIGHT_PX = 32;
const SELECTED_AGENTS_TAG_ROW_GAP_PX = 16;
const SELECTED_AGENTS_COLLAPSED_ROWS = 2;
const SELECTED_AGENTS_COLLAPSED_HEIGHT_PX =
  SELECTED_AGENTS_TAG_HEIGHT_PX * SELECTED_AGENTS_COLLAPSED_ROWS +
  SELECTED_AGENTS_TAG_ROW_GAP_PX * (SELECTED_AGENTS_COLLAPSED_ROWS - 1);

function getSkillStatus(skill: SkillResponse) {
  return skill.status?.trim().toLowerCase() ?? "draft";
}

function getSkillCategory(skill: SkillResponse) {
  return (
    skill.category_display_name?.trim() ||
    skill.category_name?.trim() ||
    expertAgentsTranslations.common.uncategorized()
  );
}

function getCategoryFilterOptions(rows: SkillResponse[]) {
  return Array.from(new Set(rows.map(getSkillCategory)))
    .filter(Boolean)
    .sort();
}

function formatDate(date: string | null | undefined) {
  return formatDateTime(date, expertAgentsTranslations.common.notAvailable());
}

function toSelectionState(ids: Set<string>): ListingRowSelectionState {
  return Object.fromEntries(Array.from(ids, (id) => [id, true]));
}

function fromSelectionState(selection: ListingRowSelectionState): Set<string> {
  return new Set(
    Object.entries(selection)
      .filter(([, isSelected]) => isSelected)
      .map(([id]) => id),
  );
}

const columns: ListingColumn<SkillResponse>[] = [
  {
    accessor: (skill) => skill.skill_name,
    header: expertAgentsTranslations.columns.name(),
    sortLabel: expertAgentsTranslations.sortLabels.name(),
    id: "name",
    grow: 1.1,
    minSize: 180,
    renderCell: (skill) => skill.skill_name,
    sortValue: (skill) => skill.skill_name,
  },
  {
    accessor: (skill) => getSkillStatus(skill),
    header: expertAgentsTranslations.columns.status(),
    sortLabel: expertAgentsTranslations.sortLabels.status(),
    id: "status",
    grow: false,
    minSize: 116,
    width: 128,
    renderCell: (skill) => {
      const status = getSkillStatus(skill);

      return (
        <ResourceStatus
          label={getStatusLabel(status)}
          status={status}
        />
      );
    },
    sortValue: (skill) => getStatusLabel(getSkillStatus(skill)),
  },
  {
    accessor: (skill) => getSkillCategory(skill),
    header: expertAgentsTranslations.columns.category(),
    sortLabel: expertAgentsTranslations.sortLabels.category(),
    id: "category",
    grow: false,
    minSize: 104,
    width: 112,
    renderCell: (skill) => getSkillCategory(skill),
    sortValue: (skill) => getSkillCategory(skill),
  },
  {
    accessor: (skill) => getOwnerSummary(skill).ownerName,
    header: expertAgentsTranslations.columns.owner(),
    sortLabel: expertAgentsTranslations.sortLabels.owner(),
    id: "owner",
    grow: false,
    minSize: 128,
    width: 144,
    renderCell: (skill) => <SkillOwnerCell skill={skill} />,
    sortValue: (skill) => getOwnerSummary(skill).ownerName,
  },
  {
    accessor: (skill) => skill.updated_at,
    header: expertAgentsTranslations.columns.lastEditTime(),
    sortLabel: expertAgentsTranslations.sortLabels.lastEditTime(),
    id: "updatedAt",
    grow: false,
    minSize: 176,
    width: 196,
    renderCell: (skill) => formatDate(skill.updated_at),
    sortValue: (skill) => getDateTime(skill.updated_at),
  },
];

function createFilters(
  rows: SkillResponse[],
  owns: (entityType: "skill", entityId: string) => boolean,
): ListingFilter<SkillResponse>[] {
  return [
    {
      id: "status",
      label: expertAgentsTranslations.filters.status(),
      matcher: (skill, value) => {
        const selected = Array.isArray(value) ? value : [value];
        const status = getSkillStatus(skill);

        return selected.some((selectedStatus) => selectedStatus === status);
      },
      options: getSkillStatusFilterOptions(SKILL_LISTING_STATUS_FILTER_VALUES),
      variant: "multi-select",
    },
    {
      id: "category",
      label: expertAgentsTranslations.filters.category(),
      matcher: (skill, value) => {
        const selected = Array.isArray(value) ? value : [value];
        return selected.includes(getSkillCategory(skill));
      },
      options: getCategoryFilterOptions(rows).map((category) => ({
        label: category,
        value: category,
      })),
      variant: "multi-select",
    },
    {
      id: "owner",
      label: expertAgentsTranslations.columns.owner(),
      matcher: (skill, value) =>
        value === MINE_FILTER_VALUE ? owns("skill", skill.skill_id) : true,
      options: [
        {
          label: translate("studio.evalNew.playSelectAgentsDrawer.ownerMine"),
          value: MINE_FILTER_VALUE,
        },
      ],
      variant: "select",
    },
  ];
}

export function SelectAgentsDrawer({
  isOpen,
  onClose,
  selectedSkillIds,
  onApply,
}: {
  isOpen: boolean;
  onClose: () => void;
  selectedSkillIds: Set<string>;
  onApply: (skillIds: Set<string>) => void;
}) {
  const [draftSelection, setDraftSelection] =
    useState<ListingRowSelectionState>(() =>
      toSelectionState(selectedSkillIds),
    );
  const skillsQuery = apiClient.skills.useList();
  // Deactivated agents are retired and cannot be used in Play (BTGAI-3776).
  const playableSkillsQuery = useMemo(
    () => ({
      ...skillsQuery,
      data: skillsQuery.data?.filter((skill) => !isDeactivatedSkill(skill)),
    }),
    [skillsQuery],
  );
  const skills = playableSkillsQuery.data;
  const { owns } = useCapabilityContext();

  // A restored selection (for example a history thread) can still hold an agent that has since
  // been deactivated. Its row and tag are hidden above, so it must not stay in the selection
  // and be applied unseen. Ids the loaded list does not mention are kept.
  const deactivatedIds = useMemo(
    () => deactivatedSkillIds(skillsQuery.data, selectedSkillIds),
    [skillsQuery.data, selectedSkillIds],
  );
  const effectiveSelection = useMemo(() => {
    if (deactivatedIds.size === 0) return draftSelection;
    return Object.fromEntries(
      Object.entries(draftSelection).filter(([id]) => !deactivatedIds.has(id)),
    );
  }, [draftSelection, deactivatedIds]);

  useEffect(() => {
    if (isOpen) setDraftSelection(toSelectionState(selectedSkillIds));
  }, [isOpen, selectedSkillIds]);

  const selectedSkills = useMemo(
    () => (skills ?? []).filter((skill) => effectiveSelection[skill.skill_id]),
    [effectiveSelection, skills],
  );
  const [isExpanded, setIsExpanded] = useState(false);
  const [overflows, setOverflows] = useState(false);
  const tagListRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = tagListRef.current;
    if (!element) return;
    const measure = () =>
      setOverflows(element.scrollHeight > element.clientHeight + 1);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [selectedSkills]);

  useEffect(() => {
    if (selectedSkills.length === 0) setIsExpanded(false);
  }, [selectedSkills.length]);

  const removeSkill = (skillId: string) => {
    setDraftSelection((current) => {
      const next = { ...current };
      delete next[skillId];
      return next;
    });
  };

  return (
    <Drawer
      hasDividers
      isOpen={isOpen}
      onClose={() => onClose()}
      testId={SELECT_AGENTS_DRAWER_TEST_ID}
      title={translate("studio.evalNew.playSelectAgentsDrawer.title")}
      primaryCallToActionComponent={
        <Button
          label={translate("studio.evalNew.playSelectAgentsDrawer.apply")}
          variant="primary"
          onClick={() => {
            onApply(fromSelectionState(effectiveSelection));
            onClose();
          }}
        />
      }
      secondaryCallToActionComponent={
        <Button
          label={translate("studio.evalNew.playSelectAgentsDrawer.cancel")}
          variant="secondary"
          onClick={onClose}
        />
      }
    >
      {/*
       * Odyssey's DataView always renders a "Select all"/"Select none" bulk-actions
       * row when hasRowSelection is set, with no prop to suppress it — so it's hidden
       * structurally (2nd child of the DataView container) in favor of the selected-
       * agent Tag list above. The drawer width is likewise overridden here since Drawer
       * has no width prop, matching the pattern ResourceDetailsDrawer uses for the same
       * MUI internals.
       */}
      <style>
        {`[data-se="${SELECT_AGENTS_DRAWER_TEST_ID}"] .MuiDrawer-paper { inline-size: min(${SELECT_AGENTS_DRAWER_WIDTH}, 100vw); width: min(${SELECT_AGENTS_DRAWER_WIDTH}, 100vw); max-inline-size: 100vw; } [data-se="${SELECT_AGENTS_DRAWER_TEST_ID}-table"] [data-se="listing-data-view-frame"] > div > div:nth-of-type(2) { display: none; }`}
      </style>
      {selectedSkills.length > 0 && (
        <Box sx={{ mb: 4 }}>
          <Box sx={{ mb: 2 }}>
            <Subordinate component="p">
              {translate(
                "studio.evalNew.playSelectAgentsDrawer.selectedAgentsCount",
                { count: selectedSkills.length },
              )}
            </Subordinate>
          </Box>
          <Box
            ref={tagListRef}
            sx={{
              overflow: "hidden",
              ...(isExpanded
                ? {}
                : { maxHeight: `${SELECTED_AGENTS_COLLAPSED_HEIGHT_PX}px` }),
            }}
          >
            <TagList
              ariaLabel={translate(
                "studio.evalNew.playSelectAgentsDrawer.selectedAgentsLabel",
              )}
            >
              {selectedSkills.map((skill) => (
                <Tag
                  key={skill.skill_id}
                  label={skill.skill_name}
                  onRemove={() => removeSkill(skill.skill_id)}
                />
              ))}
            </TagList>
          </Box>
          {(overflows || isExpanded) && (
            <Box sx={{ mt: 2 }}>
              <Link
                href="#"
                onClick={(event) => {
                  event.preventDefault();
                  setIsExpanded((current) => !current);
                }}
              >
                {isExpanded
                  ? expertAgentsTranslations.common.showLess()
                  : expertAgentsTranslations.common.viewAll()}
              </Link>
            </Box>
          )}
        </Box>
      )}
      <div data-se={`${SELECT_AGENTS_DRAWER_TEST_ID}-table`}>
        <ListingTableSection<SkillResponse, SkillResponse[]>
          config={{
            columns,
            filters: (rows) => createFilters(rows, owns),
            getRowId: (skill) => skill.skill_id,
            hasRowSelection: true,
            pagination: { pageSize: 10 },
            search: {
              label: translate(
                "studio.evalNew.playSelectAgentsDrawer.searchLabel",
              ),
              matcher: (skill, search) =>
                skill.skill_name.toLowerCase().includes(search.toLowerCase()),
            },
            selection: {
              onChange: setDraftSelection,
              selectedRowIds: effectiveSelection,
            },
            source: {
              selectRows: (data) => data,
              type: "query",
              useList: () => playableSkillsQuery,
            },
          }}
        />
      </div>
    </Drawer>
  );
}
