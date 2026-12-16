"use client";

import { memo, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "@/components/ui/toast";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { CheckCircle2, Copy, Eye, Loader2, Pencil } from "lucide-react";
import { apiClient } from "@/lib/apiClient";
import { canEditSkillByScope } from "@/lib/capabilities";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import type { Skill, SkillStatus } from "../types";
import { isSkillStatusEditable } from "@/types/studio-status";
import { getSkillStatusLabel } from "@/features/skills/skill-status";
import { ResourceStatus } from "@/components/common/status";
import { skillCardTranslations as text } from "./skill-card-translations";
import { formatDateTime } from "@/lib/format-date-time";

function SkillViewDialog({
  skill,
  open,
  onOpenChange,
}: {
  skill: Skill;
  open: boolean;
  onOpenChange: (v: boolean) => void;
}) {
  const [prompt, setPrompt] = useState<string | null>(null);
  const [promptLoading, setPromptLoading] = useState(false);

  // Fetch prompt when dialog opens (triggered by parent setting open=true)
  useEffect(() => {
    if (open && prompt === null && skill.system_prompt_name) {
      setPromptLoading(true);
      fetch(`/api/fastapi/expert-agents/${skill.skill_id}/prompt`)
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => setPrompt(data?.prompt ?? ""))
        .catch(() => setPrompt(""))
        .finally(() => setPromptLoading(false));
    }
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleOpenChange = (v: boolean) => {
    onOpenChange(v);
  };

  const guardrail = (skill.guardrail_config ?? {}) as Record<string, unknown>;
  const escalation = (skill.escalation_rule ?? {}) as Record<string, unknown>;
  const blockedTopics = Array.isArray(guardrail.blocked_topics)
    ? (guardrail.blocked_topics as string[])
    : typeof guardrail.blocked_topics === "string"
      ? (guardrail.blocked_topics as string)
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean)
      : [];
  const escalationDesc =
    typeof escalation.description === "string" ? escalation.description : "";

  return (
    <Dialog
      open={open}
      onOpenChange={handleOpenChange}
    >
      <DialogContent className="max-h-[85vh] max-w-4xl overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle className="text-lg">{skill.skill_name}</DialogTitle>
        </DialogHeader>

        <div className="space-y-5 text-sm">
          {/* Description */}
          <div>
            <p className="text-muted-foreground mb-1 text-xs font-medium tracking-wide uppercase">
              Description
            </p>
            <p className="text-sm">{skill.skill_description}</p>
          </div>

          {/* Key attributes */}
          <div className="grid grid-cols-2 gap-x-6 gap-y-3">
            <div>
              <p className="text-muted-foreground mb-1 text-xs font-medium tracking-wide uppercase">
                Coworker
              </p>
              <p>{skill.category_display_name ?? skill.category_name ?? "—"}</p>
            </div>

            {skill.collection_name && (
              <div>
                <p className="text-muted-foreground mb-1 text-xs font-medium tracking-wide uppercase">
                  RAG Collection
                </p>
                <p>{skill.collection_name}</p>
              </div>
            )}
          </div>

          {/* Tools */}
          {(skill.tools?.length ?? 0) > 0 && (
            <div>
              <p className="text-muted-foreground mb-1.5 text-xs font-medium tracking-wide uppercase">
                Tools
              </p>
              <div className="flex flex-wrap gap-1.5">
                {skill.tools!.map((t) => (
                  <Badge
                    key={t.tool_id}
                    variant="secondary"
                    className="text-xs font-normal"
                  >
                    {t.tool_name}
                  </Badge>
                ))}
              </div>
            </div>
          )}

          {/* Utterances */}
          {(skill.utterances?.length ?? 0) > 0 && (
            <div>
              <p className="text-muted-foreground mb-1.5 text-xs font-medium tracking-wide uppercase">
                Sample Utterances ({skill.utterances!.length})
              </p>
              <ul className="space-y-1 text-sm">
                {skill.utterances!.map((u) => (
                  <li
                    key={u.utterance_id}
                    className="text-muted-foreground border-l-2 border-slate-200 pl-2 text-xs"
                  >
                    {u.utterance_text}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Blocked Topics */}
          {blockedTopics.length > 0 && (
            <div>
              <p className="text-muted-foreground mb-1.5 text-xs font-medium tracking-wide uppercase">
                Blocked Topics
              </p>
              <ul className="space-y-1 text-sm">
                {blockedTopics.map((t) => (
                  <li
                    key={t}
                    className="border-l-2 border-red-200 pl-2 text-xs text-red-700"
                  >
                    {t}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Escalation Rule */}
          {escalationDesc && (
            <div>
              <p className="text-muted-foreground mb-1 text-xs font-medium tracking-wide uppercase">
                Escalation Rule
              </p>
              <p className="text-sm">{escalationDesc}</p>
            </div>
          )}

          {/* System Instruction */}
          <div>
            <p className="text-muted-foreground mb-1.5 text-xs font-medium tracking-wide uppercase">
              System Instruction
            </p>
            {promptLoading ? (
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Loading system instruction...
              </div>
            ) : prompt ? (
              <pre className="bg-muted max-h-64 overflow-y-auto rounded-md p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap">
                {prompt}
              </pre>
            ) : (
              <p className="text-muted-foreground text-xs italic">
                {skill.system_prompt_name
                  ? "Could not load system instruction."
                  : "No system instruction saved yet."}
              </p>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

interface SkillCardProps {
  skill: Skill;
}

function formatDate(dateStr: string): string {
  return formatDateTime(dateStr, "");
}

function formatApprover(email: string | null | undefined): string {
  if (!email) return "";
  // Turn "first.last@company.com" into "First Last"
  const local = email.split("@")[0];
  return local
    .split(/[._-]/)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

export const SkillCard = memo(function SkillCard({ skill }: SkillCardProps) {
  const router = useRouter();
  const queryClient = useQueryClient();
  useAuthContext();
  const {
    access,
    canUsePolicy,
    hasOwnership,
    isSuperAdmin,
    refresh: refreshCapabilities,
  } = useCapabilityContext();
  const [viewOpen, setViewOpen] = useState(false);
  const status: SkillStatus = skill.status ?? "draft";
  const toolCount = skill.tools?.length ?? 0;
  const approver = formatApprover(
    status === "draft" ? skill.created_by : skill.last_updated_by,
  );
  const approvedDate = formatDate(skill.updated_at);
  // Only a live agent has been through review; every other non-draft status was last
  // touched by an edit or a lifecycle move, so "Approved by" would be misleading.
  const approverLabel =
    status === "draft"
      ? text.createdBy()
      : status === "active"
        ? text.approvedBy()
        : text.lastUpdatedBy();

  const canEdit =
    isSkillStatusEditable(status) &&
    (isSuperAdmin
      ? canUsePolicy("skill:edit") &&
        hasOwnership("skill") &&
        status !== "active"
      : canEditSkillByScope(access, skill));

  // Deliberately NOT canEdit: that bars `active` agents (for super admins) to keep
  // live behavior from being edited in place, and an active agent is precisely the
  // one worth cloning. Cloning writes a separate draft and never touches the source,
  // so status is irrelevant here — only the skill:edit policy and ownership, matching
  // the API's _skill_edit_policy on the clone route. Non-admin branch reuses
  // canEditSkillByScope (not a bare owns()) so a scoped skill_sme sees the same clone
  // affordance the server's target-scoped skill:edit check already grants them.
  const canClone = isSuperAdmin
    ? canUsePolicy("skill:edit") && hasOwnership("skill")
    : canEditSkillByScope(access, skill);

  const cloneMutation = apiClient.skills.useClone({
    onSuccess: async (created) => {
      // The dashboard's own list query (apiClient.skills.useList, key
      // ["studio","skills","list"] — see lib/studioApi/client.ts) is now stale by one
      // row. Without this, returning to the dashboard after editing the clone can
      // still show a cached list that never includes it.
      void queryClient.invalidateQueries({
        queryKey: ["studio", "skills", "list"],
      });
      // The clone grants the caller ownership of a skill_id the client's cached
      // /api/rbac/access response has never seen. Without this, EditSkillPage's own
      // `owns("skill", ...)` check reads the stale cache, comes back false, and shows
      // "You do not have permission to edit this expert agent" for a skill the caller
      // just cloned and does in fact own. This matches the cache refresh used
      // after creating an expert agent.
      await refreshCapabilities();
      toast.success(`Cloned as “${created.skill_name}”`);
      router.push(`/coworker-skills/${created.skill_id}/edit`);
    },
    onError: (error) => {
      toast.error(error.message || "Failed to clone coworker skill");
    },
  });

  // useNamedMutation exposes the action under its own name and strips
  // mutate/mutateAsync, so this is `.clone(...)`, not `.mutate(...)`. It rejects on
  // failure — the onError toast above is the handler, so the rejection itself is
  // swallowed here to avoid an unhandled promise rejection from the click handler.
  const onClone = () => {
    void cloneMutation.clone({ skillId: skill.skill_id }).catch(() => {});
  };

  return (
    <Card className="flex flex-col justify-between space-y-1.5 p-3.5">
      {/* Header: Name + version + Status + Actions */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          <h3 className="truncate text-base leading-tight font-semibold">
            {skill.skill_name}
          </h3>
          <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500">
            v1.0
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <ResourceStatus
            label={getSkillStatusLabel(status)}
            status={status}
          />
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            title="View coworker skill"
            aria-label="View coworker skill"
            onClick={() => setViewOpen(true)}
          >
            <Eye className="h-3.5 w-3.5" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            disabled={!canEdit}
            aria-label="Edit coworker skill"
            onClick={() =>
              router.push(`/coworker-skills/${skill.skill_id}/edit`)
            }
          >
            <Pencil className="h-3.5 w-3.5" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            disabled={!canClone || cloneMutation.isPending}
            title={
              cloneMutation.isPending ? "Cloning…" : "Clone coworker skill"
            }
            aria-label={
              cloneMutation.isPending ? "Cloning…" : "Clone coworker skill"
            }
            onClick={onClone}
          >
            {cloneMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Copy className="h-3.5 w-3.5" />
            )}
          </Button>
        </div>
      </div>

      {/* Description */}
      <p className="text-muted-foreground line-clamp-2 text-[13px] leading-snug">
        {skill.skill_description}
      </p>

      {/* Tags: category, tools */}
      <div className="flex flex-wrap items-center gap-1.5">
        {(skill.category_display_name || skill.category_name) && (
          <Badge
            variant="outline"
            className="border-green-200 bg-green-50 text-[11px] font-normal text-green-700"
          >
            {skill.category_display_name ?? skill.category_name}
          </Badge>
        )}
        <Badge
          variant="outline"
          className="border-slate-200 bg-slate-50 text-[11px] font-normal text-slate-600"
        >
          {toolCount} tools
        </Badge>
      </div>

      {/* Approved by / Last updated */}
      <div className="text-muted-foreground flex items-center gap-1.5 text-xs">
        <CheckCircle2 className="h-3.5 w-3.5 text-green-500" />
        <span>
          {approverLabel}{" "}
          {approver && (
            <span className="text-foreground font-medium">{approver}</span>
          )}
        </span>
        {approver && <span className="ml-1">{approvedDate}</span>}
      </div>

      <SkillViewDialog
        skill={skill}
        open={viewOpen}
        onOpenChange={setViewOpen}
      />
    </Card>
  );
});
