"use client";

import { useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link, MenuButton, MenuItem } from "@okta/odyssey-react-mui";
import { MoreIcon } from "@okta/odyssey-react-mui/icons";
import type { ListingColumn, ListingFilter } from "@/components/common/listing";
import { ListingTableSection } from "@/components/common/listing/organisms/ListingTableSection";
import { ResourceStatus } from "@/components/common/status";
import { apiClient, type SkillResponse } from "@/lib/apiClient";
import { trackPendoEvent } from "@/lib/pendo";
import { getSkillStatusLabel as statusLabel } from "@/features/skills/skill-status";
import { getSkillOwnersText } from "@/features/skills/components/skill-owners";
import { getAdminErrorText } from "../admin-errors";
import { adminTranslations as t } from "../translations";
import { ConfirmActionDialog } from "./ConfirmActionDialog";
import {
  canDeactivate,
  canMakeActive,
  canMakeDraft,
  canMarkFailed,
  canMoveToStaging,
  canReactivate,
  canSubmitForReview,
  replacedParent,
  statusOf,
} from "./lifecycle-rules";
import type { ActionNotice } from "./useActionNotice";

type LifecycleAction =
  | "deactivate"
  | "reactivate"
  | "makeActive"
  | "makeDraft"
  | "markFailed"
  | "moveToStaging"
  | "submitForReview";

type LifecycleTabProps = {
  onManageOwners: (skillId: string) => void;
  onNotice: (notice: ActionNotice) => void;
};

export function LifecycleTab({ onManageOwners, onNotice }: LifecycleTabProps) {
  const queryClient = useQueryClient();
  const skillsQuery = apiClient.skills.useList();
  const skills = useMemo(() => skillsQuery.data ?? [], [skillsQuery.data]);
  const [pending, setPending] = useState<{
    action: LifecycleAction;
    skill: SkillResponse;
  }>();
  const [errorText, setErrorText] = useState<string>();

  const refreshAgents = () =>
    queryClient.invalidateQueries({ queryKey: ["studio", "skills"] });

  const deactivate = apiClient.skills.useDeactivate();
  const reactivate = apiClient.skills.useReactivate();
  const activate = apiClient.skills.useActivate();
  const makeDraft = apiClient.skills.useMakeDraft();
  const markFailed = apiClient.skills.useMarkFailed();
  const updateStatus = apiClient.skills.useUpdate();
  const isPending =
    markFailed.isPending ||
    updateStatus.isPending ||
    deactivate.isPending ||
    reactivate.isPending ||
    activate.isPending ||
    makeDraft.isPending;

  const close = () => {
    if (isPending) return;
    setPending(undefined);
    setErrorText(undefined);
  };

  const confirm = async () => {
    if (!pending) return;
    const { action, skill } = pending;
    setErrorText(undefined);
    try {
      if (action === "deactivate") {
        const retired = await deactivate.deactivate(skill.skill_id);
        // The server renames a retired agent; show the name it ended up with.
        const renamed = retired?.skill_name;
        onNotice({
          severity: "success",
          text:
            renamed && renamed !== skill.skill_name
              ? t.lifecycle.success.deactivatedRenamed(
                  skill.skill_name,
                  renamed,
                )
              : t.lifecycle.success.deactivated(skill.skill_name),
        });
      } else if (action === "reactivate") {
        await reactivate.reactivate(skill.skill_id);
        onNotice({
          severity: "success",
          text: t.lifecycle.success.reactivated(skill.skill_name),
        });
      } else if (action === "makeActive") {
        // Read before the call: the list refreshes afterwards and the parent is renamed.
        const replaced = replacedParent(skill, skills);
        const activated = await activate.activate(skill.skill_id);
        // Pendo derives a builder's first-published date from the earliest of these.
        trackPendoEvent("coworker_skill_status_changed", {
          object_id: skill.skill_id,
          object_type: "coworker_skill",
          previous_status: statusOf(skill),
          new_status: "active",
          timestamp: new Date().toISOString(),
        });
        const name = activated.skill_name ?? skill.skill_name;
        onNotice({
          severity: "success",
          text: replaced
            ? t.lifecycle.success.madeActiveReplacing(name, replaced.skill_name)
            : t.lifecycle.success.madeActive(name),
        });
      } else if (action === "makeDraft") {
        await makeDraft.makeDraft(skill.skill_id);
        onNotice({
          severity: "success",
          text: t.lifecycle.success.madeDraft(skill.skill_name),
        });
      } else if (action === "markFailed") {
        await markFailed.markFailed(skill.skill_id);
        onNotice({
          severity: "success",
          text: t.lifecycle.success.markedFailed(skill.skill_name),
        });
      } else if (action === "moveToStaging") {
        await updateStatus.update({
          skillId: skill.skill_id,
          body: { status: "staging" },
        });
        onNotice({
          severity: "success",
          text: t.lifecycle.success.movedToStaging(skill.skill_name),
        });
      } else {
        await updateStatus.update({
          skillId: skill.skill_id,
          body: { status: "pending" },
        });
        onNotice({
          severity: "success",
          text: t.lifecycle.success.submittedForReview(skill.skill_name),
        });
      }
      setPending(undefined);
    } catch (error) {
      // Stay open: the dialog is where the user decided, so it is where the reason belongs.
      setErrorText(getAdminErrorText(error));
    } finally {
      await refreshAgents();
    }
  };

  const columns = useMemo<ListingColumn<SkillResponse>[]>(
    () => [
      {
        accessor: (skill) => skill.skill_name,
        header: t.lifecycle.columns.name(),
        id: "name",
        grow: 1.2,
        minSize: 220,
        renderCell: (skill) => (
          <Link href={`/coworker-skills/${encodeURIComponent(skill.skill_id)}`}>
            {skill.skill_name}
          </Link>
        ),
      },
      {
        accessor: (skill) => statusOf(skill),
        header: t.lifecycle.columns.status(),
        id: "status",
        grow: false,
        minSize: 140,
        renderCell: (skill) => (
          <ResourceStatus
            label={statusLabel(statusOf(skill))}
            status={statusOf(skill)}
          />
        ),
      },
      {
        accessor: (skill) => getSkillOwnersText(skill),
        header: t.lifecycle.columns.owners(),
        id: "owners",
        grow: 1,
        minSize: 200,
      },
      {
        accessor: (skill) => skill.source_skill_name ?? "",
        header: t.lifecycle.columns.source(),
        id: "source",
        grow: 1,
        minSize: 160,
        renderCell: (skill) =>
          skill.source_skill_name ?? t.common.notAvailable(),
      },
      {
        accessor: (skill) => skill.updated_at,
        header: t.lifecycle.columns.updatedAt(),
        id: "updatedAt",
        grow: false,
        minSize: 160,
        renderCell: (skill) =>
          skill.updated_at
            ? new Date(skill.updated_at).toLocaleDateString()
            : t.common.notAvailable(),
        sortValue: (skill) =>
          skill.updated_at ? new Date(skill.updated_at).getTime() : null,
      },
      {
        enableSorting: false,
        header: "",
        id: "actions",
        grow: false,
        width: 56,
        renderCell: (skill) => (
          <MenuButton
            ariaLabel={t.common.actionsAriaLabel(skill.skill_name)}
            buttonVariant="floating"
            endIcon={<MoreIcon />}
            menuAlignment="right"
            size="small"
          >
            {canMoveToStaging(skill) ? (
              <MenuItem
                onClick={() => setPending({ action: "moveToStaging", skill })}
              >
                {t.lifecycle.actions.moveToStaging()}
              </MenuItem>
            ) : null}
            {canSubmitForReview(skill) ? (
              <MenuItem
                onClick={() => setPending({ action: "submitForReview", skill })}
              >
                {t.lifecycle.actions.submitForReview()}
              </MenuItem>
            ) : null}
            {canMakeActive(skill) ? (
              <MenuItem
                onClick={() => setPending({ action: "makeActive", skill })}
              >
                {t.lifecycle.actions.makeActive()}
              </MenuItem>
            ) : null}
            {canMakeDraft(skill) ? (
              <MenuItem
                onClick={() => setPending({ action: "makeDraft", skill })}
              >
                {t.lifecycle.actions.makeDraft()}
              </MenuItem>
            ) : null}
            {canMarkFailed(skill) ? (
              <MenuItem
                onClick={() => setPending({ action: "markFailed", skill })}
                variant="destructive"
              >
                {t.lifecycle.actions.markFailed()}
              </MenuItem>
            ) : null}
            {canReactivate(skill) ? (
              <MenuItem
                onClick={() => setPending({ action: "reactivate", skill })}
              >
                {t.lifecycle.actions.reactivate()}
              </MenuItem>
            ) : null}
            <MenuItem onClick={() => onManageOwners(skill.skill_id)}>
              {t.lifecycle.actions.manageOwners()}
            </MenuItem>
            {canDeactivate(skill) ? (
              <MenuItem
                onClick={() => setPending({ action: "deactivate", skill })}
                variant="destructive"
              >
                {t.lifecycle.actions.deactivate()}
              </MenuItem>
            ) : null}
          </MenuButton>
        ),
      },
    ],
    [onManageOwners],
  );

  const filters = (): ListingFilter<SkillResponse>[] => [
    {
      id: "status",
      label: t.lifecycle.filters.status(),
      matcher: (skill, value) =>
        (Array.isArray(value) ? value : [value]).includes(statusOf(skill)),
      options: Array.from(new Set(skills.map(statusOf)))
        .sort()
        .map((status) => ({ label: statusLabel(status), value: status })),
      variant: "multi-select",
    },
  ];

  const dialog = pending
    ? {
        deactivate: {
          body: t.lifecycle.deactivate.body(),
          confirmLabel: t.lifecycle.actions.deactivate(),
          isDestructive: true,
          title: t.lifecycle.deactivate.title(pending.skill.skill_name),
        },
        makeActive: {
          body: (() => {
            const parent = replacedParent(pending.skill, skills);
            return parent
              ? t.lifecycle.makeActive.bodyReplace(
                  pending.skill.skill_name,
                  parent.skill_name,
                )
              : t.lifecycle.makeActive.body(pending.skill.skill_name);
          })(),
          confirmLabel: t.lifecycle.actions.makeActive(),
          isDestructive: false,
          title: t.lifecycle.makeActive.title(pending.skill.skill_name),
        },
        makeDraft: {
          body: t.lifecycle.makeDraft.body(pending.skill.skill_name),
          confirmLabel: t.lifecycle.actions.makeDraft(),
          isDestructive: false,
          title: t.lifecycle.makeDraft.title(pending.skill.skill_name),
        },
        markFailed: {
          body: t.lifecycle.markFailed.body(pending.skill.skill_name),
          confirmLabel: t.lifecycle.actions.markFailed(),
          isDestructive: true,
          title: t.lifecycle.markFailed.title(pending.skill.skill_name),
        },
        moveToStaging: {
          body: t.lifecycle.moveToStaging.body(pending.skill.skill_name),
          confirmLabel: t.lifecycle.actions.moveToStaging(),
          isDestructive: false,
          title: t.lifecycle.moveToStaging.title(pending.skill.skill_name),
        },
        submitForReview: {
          body: t.lifecycle.submitForReview.body(pending.skill.skill_name),
          confirmLabel: t.lifecycle.actions.submitForReview(),
          isDestructive: false,
          title: t.lifecycle.submitForReview.title(pending.skill.skill_name),
        },
        reactivate: {
          body: t.lifecycle.reactivate.body(),
          confirmLabel: t.lifecycle.actions.reactivate(),
          isDestructive: false,
          title: t.lifecycle.reactivate.title(pending.skill.skill_name),
        },
      }[pending.action]
    : undefined;

  return (
    <>
      <ListingTableSection<SkillResponse, SkillResponse[]>
        config={{
          columns,
          density: "comfortable",
          emptyState: {
            description: t.lifecycle.emptyDescription(),
            title: t.lifecycle.emptyTitle(),
          },
          errorState: {
            description: t.common.loadError(),
            title: t.lifecycle.emptyTitle(),
          },
          filters,
          getRowId: (skill) => skill.skill_id,
          noResultsState: {
            description: t.lifecycle.noResultsDescription(),
            title: t.lifecycle.noResultsTitle(),
          },
          pagination: { pageSize: 10 },
          search: { label: t.lifecycle.searchLabel() },
          source: {
            selectRows: (data) => data,
            type: "query",
            useList: () => skillsQuery,
          },
        }}
      />
      {dialog ? (
        <ConfirmActionDialog
          {...dialog}
          errorText={errorText}
          isOpen
          isPending={isPending}
          onCancel={close}
          onConfirm={() => void confirm()}
        />
      ) : null}
    </>
  );
}
