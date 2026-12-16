"use client";

import { Button } from "@okta/odyssey-react-mui";
import { useRouter } from "next/navigation";
import { useCapabilityContext } from "@/providers/Capability";
import { resultText as t } from "./translations";

export function RerunExperimentButton({
  evalId,
  datasetId,
  sourceSkillIds,
  isRunning,
  variant = "secondary",
}: {
  evalId?: string | null;
  datasetId?: string;
  sourceSkillIds?: string[] | null;
  isRunning: boolean;
  variant?: "secondary" | "floating";
}) {
  const access = useCapabilityContext();
  const router = useRouter();
  // Mirrors eval_rerun's decision order in eval_routes.py: the eval_run:run policy floor is
  // necessary but not sufficient — the backend also requires owning at least one of the
  // source eval's skills (super admin bypasses). A policy tier below "owner" (skill_sme,
  // any_user) would otherwise enable this button for callers who 403 on click.
  const ownsSource =
    access.isSuperAdmin ||
    (sourceSkillIds?.some((id) => access.owns("skill", id)) ?? false);
  const canRun =
    !access.isLoading &&
    !access.error &&
    access.canUsePolicy("eval_run:run") &&
    ownsSource;
  return (
    <Button
      label={t("rerun")}
      variant={variant}
      isDisabled={isRunning || !evalId || !datasetId || !canRun}
      tooltipText={!evalId ? t("rerunUnavailable") : undefined}
      onClick={() => {
        if (evalId && datasetId && canRun && !isRunning)
          router.push(
            `/datasets/experiments/new?${new URLSearchParams({ datasetId, rerunEvalId: evalId })}`,
          );
      }}
    />
  );
}
