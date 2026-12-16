"use client";

import { severityForSimilarity } from "../edit-expert-agent-new/collision-matches";
import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { GlobalStyles, Menu as MuiMenu } from "@mui/material";
import { validate as isUuid } from "uuid";
import {
  Accordion,
  Box,
  Button,
  CircularProgress,
  Dialog,
  Link,
  MenuButton,
  MenuItem,
  Paragraph,
  Stack,
} from "@okta/odyssey-react-mui";
import { ChevronDownIcon, MoreIcon } from "@okta/odyssey-react-mui/icons";

import {
  DismissibleCallout,
  LoadingSkeleton,
  SkeletonShimmer,
  SUCCESS_TOAST_AUTO_DISMISS_MS,
} from "@/components/common/feedback";
import { Toaster } from "@/components/ui/sonner";
import { CloneOrigin } from "../CloneOrigin";
import { ResourceDetailsDrawer } from "@/components/common/details-drawer";
import { ResourceStatus } from "@/components/common/status";
import { DetailsKeyValueItem } from "@/components/common/details-drawer/atoms/DetailsKeyValueItem";
import { DetailsKeyValueGrid } from "@/components/common/details-drawer/molecules/DetailsKeyValueGrid";
import {
  ListingPageTemplate,
  PlainTextTooltip,
  type ListingColumn,
  type ListingFilter,
} from "@/components/common/listing";
import { getAdminErrorText } from "@/features/admin/admin-errors";
import { apiClient, StudioApiError, type SkillResponse } from "@/lib/apiClient";
import { canEditSkillByScope, canManageReviewers } from "@/lib/capabilities";
import {
  SKILL_LISTING_STATUS_FILTER_VALUES,
  SKILL_CLONEABLE_STATUS_VALUES,
  isDeactivatedSkill,
  isSkillStatusEditable,
  type SkillStatus,
} from "@/types/studio-status";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import {
  formatDate as formatDateShared,
  getDateTime as getDateTimeShared,
} from "../../format-date";
import {
  getSkillStatusFilterOptions,
  getSkillStatusLabel as getStatusLabel,
  isKnownSkillStatus,
  parseSkillStatus,
} from "../../skill-status";
import { expertAgentsTranslations } from "./translations";
import { getOwnerSummary } from "../skill-owners";
import { SkillOwnerCell } from "../SkillOwnerCell";
import { useAgentDrawerNavigation } from "./use-agent-drawer-navigation";
import { ExpertAgentUtterances } from "./ExpertAgentUtterances";
import { expertAgentsBrowseStyles } from "./index.styles";
import {
  ExpertAgentCollectionFields,
  ExpertAgentDescription,
  ExpertAgentOwners,
} from "./ExpertAgentMetadata";

const CLONEABLE_STATUSES: ReadonlySet<SkillStatus> = new Set(
  SKILL_CLONEABLE_STATUS_VALUES,
);
const DESCRIPTION_PREVIEW_LENGTH = 48;
const SYSTEM_INSTRUCTION_PREVIEW_LENGTH = 620;

const columnSizes = {
  actions: {
    grow: false,
    maxSize: 56,
    minSize: 48,
    width: 56,
  },
  category: {
    grow: false,
    maxSize: 128,
    minSize: 104,
    width: 112,
  },
  description: {
    grow: 1.4,
    maxSize: 360,
    minSize: 260,
    width: 320,
  },
  name: {
    grow: 1.1,
    minSize: 220,
    width: 240,
  },
  owner: {
    grow: 0.9,
    minSize: 180,
    width: 200,
  },
  status: {
    grow: false,
    maxSize: 140,
    minSize: 116,
    width: 128,
  },
  updatedAt: {
    grow: false,
    maxSize: 208,
    minSize: 176,
    width: 196,
  },
} satisfies Record<string, Partial<ListingColumn<SkillResponse>>>;

function getSkillStatus(skill: SkillResponse) {
  return skill.status?.trim().toLowerCase() ?? "draft";
}

function isCloneableSkill(skill: SkillResponse) {
  // Display defaults must not grant clone eligibility to a blank or unknown status.
  const status = skill.status?.trim() ? parseSkillStatus(skill) : undefined;
  return status !== undefined && CLONEABLE_STATUSES.has(status);
}

function getSkillCategory(skill: SkillResponse) {
  return (
    skill.category_display_name?.trim() ||
    skill.category_name?.trim() ||
    expertAgentsTranslations.common.uncategorized()
  );
}

function getCategoryFilterOptions(
  rows: SkillResponse[],
  categories: Array<{ category_name: string; display_name: string }>,
) {
  return Array.from(
    new Set([
      ...categories.map((category) =>
        (category.display_name || category.category_name).trim(),
      ),
      ...rows.map(getSkillCategory),
    ]),
  )
    .filter(Boolean)
    .sort();
}

function formatDate(date: string | null | undefined) {
  return formatDateShared(date, expertAgentsTranslations.common.notAvailable());
}

function getDateTime(date: string | null | undefined) {
  return getDateTimeShared(date);
}

function getDescriptionPreview(description: string) {
  if (description.length <= DESCRIPTION_PREVIEW_LENGTH) return description;

  return `${description.slice(0, DESCRIPTION_PREVIEW_LENGTH).trim()}...`;
}

function SkillDescriptionCell({ description }: { description: string }) {
  const preview = getDescriptionPreview(description);

  return <PlainTextTooltip text={description}>{preview}</PlainTextTooltip>;
}

function formatOptionalValue(value: string | number | null | undefined) {
  if (value === null || value === undefined || value === "")
    return expertAgentsTranslations.common.notAvailable();

  return String(value);
}

function getLastEditText(skill: SkillResponse) {
  const editedAt = formatDate(skill.updated_at);
  const editedBy = formatOptionalValue(skill.last_updated_by);

  if (
    editedAt === expertAgentsTranslations.common.notAvailable() &&
    editedBy === expertAgentsTranslations.common.notAvailable()
  )
    return expertAgentsTranslations.common.notAvailable();
  if (editedBy === expertAgentsTranslations.common.notAvailable())
    return editedAt;

  return expertAgentsTranslations.drawer.lastEditBy(editedAt, editedBy);
}

function ExpertAgentDisclosureSection({
  children,
  count,
  title,
}: {
  children: ReactNode;
  count?: number;
  title: string;
}) {
  const resolvedTitle =
    typeof count === "number" ? title + " (" + count + ")" : title;

  return (
    <Accordion
      label={resolvedTitle}
      variant="default"
    >
      {children}
    </Accordion>
  );
}

function ExpertAgentExpandableText({ value }: { value: string }) {
  const [isExpanded, setIsExpanded] = useState(false);
  const trimmedValue = value.trim();
  const shouldTruncate =
    trimmedValue.length > SYSTEM_INSTRUCTION_PREVIEW_LENGTH;
  const visibleValue =
    shouldTruncate && !isExpanded
      ? `${trimmedValue.slice(0, SYSTEM_INSTRUCTION_PREVIEW_LENGTH).trim()}...`
      : trimmedValue;

  if (!trimmedValue) {
    return (
      <Paragraph>{expertAgentsTranslations.common.notAvailable()}</Paragraph>
    );
  }

  return (
    <Box sx={{ display: "grid", gap: 1 }}>
      <Box
        component="p"
        sx={{
          color: "text.primary",
          fontSize: "1rem",
          lineHeight: 1.7,
          m: 0,
          whiteSpace: "pre-wrap",
        }}
      >
        {visibleValue}
        {shouldTruncate ? " " : null}
        {shouldTruncate ? (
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
        ) : null}
      </Box>
    </Box>
  );
}

function getPromptText(data: unknown) {
  if (!data || typeof data !== "object") return undefined;

  const prompt = (data as { prompt?: unknown }).prompt;

  return typeof prompt === "string" ? prompt : undefined;
}

function ExpertAgentSystemInstruction({ skillId }: { skillId: string }) {
  const prompt = apiClient.skills.usePrompt({ skillId });

  if (prompt.isLoading || (prompt.isFetching && !prompt.data)) {
    return (
      <LoadingSkeleton
        label={expertAgentsTranslations.prompt.loading()}
        rows={3}
        height={20}
      />
    );
  }

  if (prompt.isError) {
    return (
      <DismissibleCallout
        role="alert"
        severity="error"
        text={expertAgentsTranslations.prompt.errorText()}
        title={expertAgentsTranslations.prompt.errorTitle()}
        linkText={expertAgentsTranslations.drawer.retry()}
        onLinkClick={() => void prompt.refetch()}
      />
    );
  }

  return (
    <ExpertAgentExpandableText
      value={
        getPromptText(prompt.data) ??
        expertAgentsTranslations.common.notAvailable()
      }
    />
  );
}

function ExpertAgentDrawerSkeleton() {
  return (
    <LoadingSkeleton label={expertAgentsTranslations.drawer.loading()}>
      <Stack spacing={4}>
        <SkeletonShimmer
          width="25%"
          height={16}
        />
        <SkeletonShimmer
          width="85%"
          height={24}
        />
        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
            gap: 4,
          }}
        >
          {Array.from({ length: 4 }, (_, index) => (
            <Stack
              key={index}
              spacing={2}
            >
              <SkeletonShimmer
                width="40%"
                height={16}
              />
              <SkeletonShimmer
                width="65%"
                height={24}
              />
            </Stack>
          ))}
        </Box>
        {Array.from({ length: 3 }, (_, index) => (
          <Stack
            key={index}
            spacing={2}
          >
            <SkeletonShimmer
              width="20%"
              height={16}
            />
            <SkeletonShimmer
              width={index === 1 ? "65%" : "40%"}
              height={24}
            />
          </Stack>
        ))}
        <SkeletonShimmer height={48} />
        <SkeletonShimmer height={48} />
      </Stack>
    </LoadingSkeleton>
  );
}

const PLATFORM_SLACK_CHANNEL_URL =
  "https://okta.enterprise.slack.com/archives/C0C9PCGGLAV";

function ExpertAgentDrawerDetails({ skill }: { skill: SkillResponse }) {
  const status = getSkillStatus(skill);
  const lifecycleStatus = parseSkillStatus(skill);
  const [utterancesExpanded, setUtterancesExpanded] = useState(false);

  return (
    <Stack spacing={4}>
      {lifecycleStatus === "draft" && (
        <Stack spacing={2}>
          <Box>
            <DismissibleCallout
              severity="info"
              role="status"
              title={expertAgentsTranslations.drawer.draftNextSteps()}
            >
              <Box
                component="ol"
                sx={expertAgentsBrowseStyles.draftNextSteps}
              >
                <li>
                  <Link
                    href={`/coworker-skills/${skill.skill_id}/edit?step=set-utterances`}
                  >
                    {expertAgentsTranslations.drawer.fixCollisions()}
                  </Link>
                </li>
                <li>
                  <Link href="/datasets">
                    {expertAgentsTranslations.drawer.evaluateAgent()}
                  </Link>
                </li>
              </Box>
            </DismissibleCallout>
          </Box>
        </Stack>
      )}
      {lifecycleStatus === "failed" && (
        <Box>
          <DismissibleCallout
            severity="error"
            role="alert"
          >
            {expertAgentsTranslations.drawer.failedMessage()}
            <br />
            {expertAgentsTranslations.drawer.failedSlackChannel()}{" "}
            <Link
              href={PLATFORM_SLACK_CHANNEL_URL}
              target="_blank"
              rel="noopener noreferrer"
            >
              {expertAgentsTranslations.drawer.failedSlackChannelName()}
            </Link>
          </DismissibleCallout>
        </Box>
      )}
      <DetailsKeyValueGrid>
        <DetailsKeyValueItem
          label={expertAgentsTranslations.drawer.description()}
          span="full"
          value={<ExpertAgentDescription value={skill.skill_description} />}
        />
        <DetailsKeyValueItem
          label={expertAgentsTranslations.columns.status()}
          value={
            <ResourceStatus
              label={getStatusLabel(status)}
              status={status}
            />
          }
        />
        <DetailsKeyValueItem
          label={expertAgentsTranslations.columns.category()}
          value={getSkillCategory(skill)}
        />
        <ExpertAgentCollectionFields skill={skill} />
        <DetailsKeyValueItem
          label={expertAgentsTranslations.columns.owner()}
          span="full"
          value={<ExpertAgentOwners skill={skill} />}
        />
        <DetailsKeyValueItem
          label={expertAgentsTranslations.drawer.lastEdit()}
          span="full"
          value={getLastEditText(skill)}
        />
      </DetailsKeyValueGrid>

      <Box sx={expertAgentsBrowseStyles.drawerSections}>
        <ExpertAgentDisclosureSection
          title={expertAgentsTranslations.accordions.systemInstruction()}
        >
          <ExpertAgentSystemInstruction skillId={skill.skill_id} />
        </ExpertAgentDisclosureSection>
        <ExpertAgentUtterances
          skill={skill}
          isExpanded={utterancesExpanded}
          onExpandedChange={setUtterancesExpanded}
        />
      </Box>
    </Stack>
  );
}

type ExpertAgentMenuAction = {
  id: string;
  isDisabled?: boolean;
  label: string;
  onClick?: () => void;
  variant?: "default" | "destructive";
};

type SavedAgentNotice = {
  id?: string;
  name: string;
};

function useCloneExpertAgent(onCreated: () => void) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { refresh: refreshCapabilities } = useCapabilityContext();
  const [sourceId, setSourceId] = useState<string>();
  const [notice, setNotice] = useState<"error">();
  const [createdSkill, setCreatedSkill] = useState<SkillResponse>();
  const [accessError, setAccessError] = useState(false);
  const [isRestoringAccess, setIsRestoringAccess] = useState(false);
  const restoringAccess = useRef(false);
  const isMounted = useRef(true);
  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
    };
  }, []);

  const openCreatedSkill = async (created: SkillResponse) => {
    if (restoringAccess.current) return;
    restoringAccess.current = true;
    setAccessError(false);
    setIsRestoringAccess(true);
    try {
      await refreshCapabilities({ throwOnError: true });
      if (isMounted.current)
        router.push(`/coworker-skills/${created.skill_id}/edit?step=profile`);
    } catch {
      if (isMounted.current) setAccessError(true);
    } finally {
      restoringAccess.current = false;
      if (isMounted.current) setIsRestoringAccess(false);
    }
  };

  // Both drawer and list actions share this confirmation and mutation lifecycle.
  const cloneMutation = apiClient.skills.useClone({
    onSuccess: async (created) => {
      if (!isMounted.current) return;
      setSourceId(undefined);
      onCreated();
      setCreatedSkill(created);
      // The dashboard's own list query is now stale by one row; without this,
      // returning here after editing the clone can still show a cached list that
      // never includes it.
      void queryClient.invalidateQueries({
        queryKey: ["studio", "skills", "list"],
      });
      // The clone grants the caller ownership of a skill_id the client's cached
      // /api/rbac/access response has never seen — refresh so the edit page's own
      // ownership check doesn't 403 a skill the caller just cloned.
      await openCreatedSkill(created);
    },
    onError: () => {
      setNotice("error");
    },
  });
  return {
    ...cloneMutation,
    isBusy: cloneMutation.isPending || isRestoringAccess,
    sourceId,
    notice,
    accessError,
    isRestoringAccess,
    retryAccess: () => {
      if (createdSkill) void openCreatedSkill(createdSkill);
    },
    requestClone: (id: string) => {
      if (restoringAccess.current || cloneMutation.isPending) return;
      setNotice(undefined);
      setSourceId(id);
    },
    cancel: () => {
      if (!cloneMutation.isPending) setSourceId(undefined);
    },
    confirm: () => {
      if (!sourceId || cloneMutation.isPending || restoringAccess.current)
        return;
      setNotice(undefined);
      void cloneMutation.clone({ skillId: sourceId }).catch(() => {});
    },
  };
}

// Moving to staging and submitting for review are blocked by overlaps with
// skills that are live or on their way there; drafts and failed skills are
// ignored.
const PROMOTION_COLLISION_STATUSES: SkillStatus[] = [
  "active",
  "pending",
  "staging",
];

type PromotionStatus = "staging" | "pending";

// The API refuses a promotion when the skill's parent or clone already holds the target status.
const isCloneSameStatusError = (error: unknown) => {
  if (!(error instanceof StudioApiError)) return false;
  const detail = (error.body as { detail?: { code?: unknown } } | undefined)
    ?.detail;
  return detail?.code === "SKILL_CLONE_SAME_STATUS";
};

const conflictingSkillName = (error: unknown) => {
  if (!(error instanceof StudioApiError)) return undefined;
  const name = (
    error.body as { detail?: { conflicting_skill_name?: unknown } } | undefined
  )?.detail?.conflicting_skill_name;
  return typeof name === "string" && name ? name : undefined;
};

// onRefused runs when a promotion is blocked, so the caller can close the
// details drawer that would otherwise cover the listing's refusal banner.
function useSkillPromotion(onRefused: () => void, isSuperAdmin: boolean) {
  const queryClient = useQueryClient();
  const [stagingId, setStagingId] = useState<string>();
  const [reviewId, setReviewId] = useState<string>();
  const [draftId, setDraftId] = useState<string>();
  const [hasError, setHasError] = useState(false);
  const [hasSubmitError, setHasSubmitError] = useState(false);
  const [hasDraftError, setHasDraftError] = useState(false);
  const [isCheckingCollisions, setIsCheckingCollisions] = useState(false);
  const [collision, setCollision] = useState<{
    skillId: string;
    status: PromotionStatus;
  }>();
  const [cloneConflict, setCloneConflict] = useState<{
    status: PromotionStatus;
    skillName?: string;
  }>();
  const [promotedSkill, setPromotedSkill] = useState<{
    name: string;
    status: PromotionStatus;
  }>();
  // Identifies the in-flight collision check so a cancelled one cannot
  // promote the skill when it resolves.
  const collisionCheckRef = useRef<AbortController | undefined>(undefined);

  useEffect(() => {
    if (!promotedSkill) return;
    const timer = setTimeout(
      () => setPromotedSkill(undefined),
      SUCCESS_TOAST_AUTO_DISMISS_MS,
    );
    return () => clearTimeout(timer);
  }, [promotedSkill]);
  useEffect(() => () => collisionCheckRef.current?.abort(), []);

  const updateMutation = apiClient.skills.useUpdate({
    onSuccess: (skill, variables) => {
      const status = variables.body.status;
      if ((status === "staging" || status === "pending") && skill?.skill_name) {
        setPromotedSkill({ name: skill.skill_name, status });
      }
      setStagingId(undefined);
      setReviewId(undefined);
      setDraftId(undefined);
      void queryClient.invalidateQueries({
        queryKey: ["studio", "skills"],
      });
    },
    onError: (error, variables) => {
      const status = variables.body.status;
      if (
        (status === "staging" || status === "pending") &&
        isCloneSameStatusError(error)
      ) {
        setCloneConflict({ status, skillName: conflictingSkillName(error) });
        setStagingId(undefined);
        setReviewId(undefined);
        onRefused();
        return;
      }
      if (status === "pending") setHasSubmitError(true);
      else if (status === "draft") setHasDraftError(true);
      else setHasError(true);
    },
  });
  const changeStatus = (
    skillId: string,
    status: "draft" | "staging" | "pending",
  ) => {
    if (updateMutation.isPending) return;
    setHasError(false);
    setHasSubmitError(false);
    setHasDraftError(false);
    void updateMutation.update({ skillId, body: { status } }).catch(() => {});
  };

  const checkAndPromote = async (skillId: string, status: PromotionStatus) => {
    if (isCheckingCollisions || updateMutation.isPending) return;
    const setCheckError =
      status === "staging" ? setHasError : setHasSubmitError;
    const controller = new AbortController();
    collisionCheckRef.current = controller;
    setCheckError(false);
    setIsCheckingCollisions(true);
    try {
      const skill = await apiClient.skills.get({ skillId });
      const result = await apiClient.skills.checkCollisions(
        {
          skill_id: skillId,
          statuses: PROMOTION_COLLISION_STATUSES,
          utterances: (skill.utterances ?? []).map(
            (utterance) => utterance.utterance_text,
          ),
        },
        controller.signal,
      );
      if (collisionCheckRef.current !== controller) return;
      const hasBlockingCollision = result.utterance_collisions.some(
        (match) => severityForSimilarity(match.similarity) === "high",
      );
      if (hasBlockingCollision) {
        setCollision({ skillId, status });
        setStagingId(undefined);
        setReviewId(undefined);
        onRefused();
        return;
      }
      changeStatus(skillId, status);
    } catch {
      if (collisionCheckRef.current === controller) setCheckError(true);
    } finally {
      if (collisionCheckRef.current === controller) {
        collisionCheckRef.current = undefined;
        setIsCheckingCollisions(false);
      }
    }
  };

  const [adminRequest, setAdminRequest] = useState<{
    kind: "deactivate" | "withdraw";
    skillId: string;
  }>();
  const [adminError, setAdminError] = useState<string>();
  const adminOptions = {
    onSuccess: () => {
      setAdminRequest(undefined);
      void queryClient.invalidateQueries({ queryKey: ["studio", "skills"] });
    },
    onError: (error: unknown) => setAdminError(getAdminErrorText(error)),
  };
  const deactivateMutation = apiClient.skills.useDeactivate(adminOptions);
  const makeDraftMutation = apiClient.skills.useMakeDraft(adminOptions);
  const isAdminPending =
    deactivateMutation.isPending ||
    makeDraftMutation.isPending ||
    updateMutation.isPending;
  // make-draft is super-admin only; owners withdraw through the owner-scoped
  // update, which allows pending -> draft as a status-only change.
  const withdrawAsOwner = (skillId: string) =>
    updateMutation
      .update({ skillId, body: { status: "draft" } })
      .then(() => setAdminRequest(undefined))
      .catch((error: unknown) => setAdminError(getAdminErrorText(error)));

  return {
    stagingId,
    draftId,
    hasError,
    hasSubmitError,
    hasDraftError,
    adminRequest,
    adminError,
    isAdminPending,
    requestAdminAction: (kind: "deactivate" | "withdraw", skillId: string) => {
      setAdminError(undefined);
      setAdminRequest({ kind, skillId });
    },
    cancelAdminAction: () => {
      if (!isAdminPending) setAdminRequest(undefined);
    },
    confirmAdminAction: () => {
      if (!adminRequest || isAdminPending) return;
      setAdminError(undefined);
      const run =
        adminRequest.kind === "deactivate"
          ? deactivateMutation.deactivate(adminRequest.skillId)
          : isSuperAdmin
            ? makeDraftMutation.makeDraft(adminRequest.skillId)
            : withdrawAsOwner(adminRequest.skillId);
      void run.catch(() => {});
    },
    isPending: updateMutation.isPending,
    isCheckingCollisions,
    collision,
    cloneConflict,
    promotedSkill,
    dismissCollision: () => setCollision(undefined),
    dismissCloneConflict: () => setCloneConflict(undefined),
    dismissPromoted: () => setPromotedSkill(undefined),
    requestMoveToStaging: (skillId: string) => {
      setHasError(false);
      setHasSubmitError(false);
      setCollision(undefined);
      setCloneConflict(undefined);
      setStagingId(skillId);
    },
    cancel: () => {
      if (updateMutation.isPending) return;
      collisionCheckRef.current?.abort();
      collisionCheckRef.current = undefined;
      setIsCheckingCollisions(false);
      setStagingId(undefined);
      setReviewId(undefined);
      setDraftId(undefined);
    },
    confirmMoveToStaging: async () => {
      if (stagingId) await checkAndPromote(stagingId, "staging");
    },
    reviewId,
    requestSubmitForReview: (skillId: string) => {
      setHasSubmitError(false);
      setCollision(undefined);
      setCloneConflict(undefined);
      setReviewId(skillId);
    },
    confirmSubmitForReview: async () => {
      if (reviewId) await checkAndPromote(reviewId, "pending");
    },
    requestMoveToDraft: (skillId: string) => {
      setHasDraftError(false);
      setDraftId(skillId);
    },
    confirmMoveToDraft: () => {
      if (draftId) changeStatus(draftId, "draft");
    },
  };
}

function ExpertAgentActionsMenu({
  canClone,
  canDeactivate,
  canEdit,
  canPromote,
  isSuperAdmin,
  skill,
  cloneMutation,
  promotion,
}: {
  canClone: boolean;
  canDeactivate: boolean;
  canEdit: boolean;
  canPromote: boolean;
  isSuperAdmin: boolean;
  skill: SkillResponse;
  cloneMutation: ReturnType<typeof useCloneExpertAgent>;
  promotion: ReturnType<typeof useSkillPromotion>;
}) {
  const router = useRouter();
  const status = parseSkillStatus(skill);
  const editHref = `/coworker-skills/${skill.skill_id}/edit`;
  const onEdit = () => router.push(editHref);
  const onEvalTesting = () => router.push("/datasets");
  const onPlayWithAgent = () =>
    router.push(`/play?skillId=${encodeURIComponent(skill.skill_id)}`);

  useEffect(() => {
    router.prefetch(editHref);
  }, [editHref, router]);

  // useNamedMutation exposes the action under its own name and strips
  // mutate/mutateAsync, so this is `.clone(...)`, not `.mutate(...)`. It rejects on
  // failure — the onError banner is the handler, so the rejection itself is
  // swallowed here to avoid an unhandled promise rejection from the click handler.
  const onClone = () => {
    if (!canClone || cloneMutation.isBusy) return;
    cloneMutation.requestClone(skill.skill_id);
  };

  const editAction: ExpertAgentMenuAction = {
    id: "edit",
    isDisabled: !canEdit || status === "pending",
    label: expertAgentsTranslations.actions.edit(),
    onClick: onEdit,
  };
  const cloneAction: ExpertAgentMenuAction = {
    id: "clone",
    isDisabled: !canClone || cloneMutation.isBusy,
    label: cloneMutation.isPending
      ? expertAgentsTranslations.actions.cloning()
      : expertAgentsTranslations.actions.cloneMenu(),
    onClick: onClone,
  };
  const evalTestingAction: ExpertAgentMenuAction = {
    id: "eval",
    label: expertAgentsTranslations.actions.evalTesting(),
    onClick: onEvalTesting,
  };
  const playWithAgentAction: ExpertAgentMenuAction = {
    id: "play",
    label: expertAgentsTranslations.actions.play(),
    onClick: onPlayWithAgent,
  };
  const addOwnersAction: ExpertAgentMenuAction = {
    id: "owners",
    isDisabled: !canEdit || status === "pending",
    label: expertAgentsTranslations.actions.addOwners(),
    onClick: () => {
      if (canEdit && status !== "pending")
        router.push(`${editHref}?step=ownership`);
    },
  };
  const deactivateAction: ExpertAgentMenuAction = {
    id: "deactivate",
    isDisabled: !canDeactivate,
    label: expertAgentsTranslations.actions.deactivate(),
    onClick: () => {
      if (canDeactivate)
        promotion.requestAdminAction("deactivate", skill.skill_id);
    },
    variant: "destructive" as const,
  };
  const moveToStagingAction: ExpertAgentMenuAction = {
    id: "move-to-staging",
    isDisabled: !canEdit || promotion.isPending,
    label: expertAgentsTranslations.actions.moveToStaging(),
    onClick: () => promotion.requestMoveToStaging(skill.skill_id),
  };
  const submitForReviewAction: ExpertAgentMenuAction = {
    id: "submit",
    isDisabled: !canPromote || promotion.isPending,
    label: expertAgentsTranslations.actions.submitForReview(),
    onClick: () => promotion.requestSubmitForReview(skill.skill_id),
  };
  const moveToDraftAction: ExpertAgentMenuAction = {
    id: "move-to-draft",
    isDisabled: !canPromote || promotion.isPending,
    label: expertAgentsTranslations.actions.moveToDraft(),
    onClick: () => promotion.requestMoveToDraft(skill.skill_id),
  };
  const canWithdraw = isSuperAdmin || canPromote;
  const withdrawFromReviewAction: ExpertAgentMenuAction = {
    id: "withdraw",
    isDisabled: !canWithdraw,
    label: expertAgentsTranslations.actions.withdrawFromReview(),
    onClick: () => {
      if (canWithdraw) promotion.requestAdminAction("withdraw", skill.skill_id);
    },
  };

  const actionsByStatus: Record<SkillStatus, (typeof editAction)[]> = {
    // Read-only and retired: nothing to edit, evaluate or chat with (BTGAI-3776).
    deactivated: [],
    failed: [
      editAction,
      cloneAction,
      ...(canDeactivate ? [deactivateAction] : []),
    ],
    active: [
      editAction,
      cloneAction,
      evalTestingAction,
      playWithAgentAction,
      addOwnersAction,
      deactivateAction,
    ],
    draft: [
      editAction,
      cloneAction,
      moveToStagingAction,
      evalTestingAction,
      playWithAgentAction,
      addOwnersAction,
      ...(canDeactivate ? [deactivateAction] : []),
    ],
    staging: [
      editAction,
      cloneAction,
      submitForReviewAction,
      moveToDraftAction,
      evalTestingAction,
      playWithAgentAction,
      addOwnersAction,
      ...(canDeactivate ? [deactivateAction] : []),
    ],
    pending: [
      editAction,
      cloneAction,
      withdrawFromReviewAction,
      evalTestingAction,
      playWithAgentAction,
      addOwnersAction,
      ...(canDeactivate ? [deactivateAction] : []),
    ],
  };

  const actions = (
    status === undefined ? actionsByStatus.draft : actionsByStatus[status]
  ).filter((action) => action.id !== "clone" || isCloneableSkill(skill));

  if (!actions.length) return null;

  return (
    <MenuButton
      ariaLabel={expertAgentsTranslations.actions.menuAriaLabel()}
      buttonVariant="floating"
      endIcon={<MoreIcon />}
      menuAlignment="right"
      size="small"
    >
      {actions.map((action) => (
        <MenuItem
          key={action.id}
          isDisabled={action.isDisabled}
          onClick={action.onClick}
          variant={action.variant}
        >
          {action.label}
        </MenuItem>
      ))}
    </MenuButton>
  );
}

function ExpertAgentDrawerMenu({
  isDisabled,
  isPendingReview,
  canEdit,
  canPromote,
  isSuperAdmin,
  onEdit,
  onEvalTesting,
  onPlayWithAgent,
  skill,
  canClone,
  cloneMutation,
  promotion,
}: {
  canPromote: boolean;
  isSuperAdmin: boolean;
  promotion: ReturnType<typeof useSkillPromotion>;
  isDisabled: boolean;
  isPendingReview: boolean;
  canEdit: boolean;
  onEdit: () => void;
  onEvalTesting: () => void;
  onPlayWithAgent: () => void;
  skill?: SkillResponse;
  canClone: boolean;
  cloneMutation: ReturnType<typeof useCloneExpertAgent>;
}) {
  const router = useRouter();
  const id = useId();
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);
  const isOpen = Boolean(anchorEl) && !isDisabled;
  const closeMenu = () => setAnchorEl(null);
  const openEvalTesting = () => {
    closeMenu();
    if (!isDisabled) onEvalTesting();
  };
  const openPlayWithAgent = () => {
    closeMenu();
    if (!isDisabled) onPlayWithAgent();
  };

  useEffect(() => {
    if (isDisabled) setAnchorEl(null);
  }, [isDisabled]);

  return (
    <span data-expert-agent-footer-menu>
      <Button
        id={`${id}-button`}
        label={expertAgentsTranslations.actions.more()}
        variant="secondary"
        endIcon={<ChevronDownIcon />}
        isDisabled={isDisabled}
        ariaHasPopup="menu"
        ariaControls={isOpen ? `${id}-menu` : undefined}
        ariaExpanded={isOpen}
        onClick={(event) => {
          if (!isDisabled) setAnchorEl(event.currentTarget);
        }}
      />
      <MuiMenu
        anchorEl={anchorEl}
        open={isOpen}
        onClose={closeMenu}
        anchorOrigin={{ vertical: "top", horizontal: "left" }}
        transformOrigin={{ vertical: "bottom", horizontal: "left" }}
        sx={expertAgentsBrowseStyles.drawerMenu}
        MenuListProps={{ id: `${id}-menu`, "aria-labelledby": `${id}-button` }}
      >
        <MenuItem
          isDisabled={!canEdit}
          hasInitialFocus={canEdit}
          onClick={() => {
            closeMenu();
            if (!isDisabled && canEdit) onEdit();
          }}
        >
          {expertAgentsTranslations.actions.edit()}
        </MenuItem>
        {skill && isCloneableSkill(skill) ? (
          <MenuItem
            isDisabled={!canClone || cloneMutation.isBusy}
            onClick={() => {
              if (isDisabled || !canClone || !skill || cloneMutation.isBusy)
                return;
              closeMenu();
              cloneMutation.requestClone(skill.skill_id);
            }}
          >
            {cloneMutation.isPending
              ? expertAgentsTranslations.actions.cloning()
              : expertAgentsTranslations.actions.cloneMenu()}
          </MenuItem>
        ) : null}
        {skill && parseSkillStatus(skill) === "staging" ? (
          <MenuItem
            isDisabled={!canPromote || promotion.isPending}
            onClick={() => {
              closeMenu();
              if (!isDisabled && canPromote)
                promotion.requestSubmitForReview(skill.skill_id);
            }}
          >
            {expertAgentsTranslations.actions.submitForReview()}
          </MenuItem>
        ) : null}
        {skill && parseSkillStatus(skill) === "staging" ? (
          <MenuItem
            isDisabled={!canPromote || promotion.isPending}
            onClick={() => {
              closeMenu();
              if (!isDisabled && canPromote)
                promotion.requestMoveToDraft(skill.skill_id);
            }}
          >
            {expertAgentsTranslations.actions.moveToDraft()}
          </MenuItem>
        ) : null}
        {isPendingReview ? (
          <MenuItem
            isDisabled={!isSuperAdmin && !canPromote}
            onClick={() => {
              closeMenu();
              if (!isDisabled && (isSuperAdmin || canPromote) && skill)
                promotion.requestAdminAction("withdraw", skill.skill_id);
            }}
          >
            {expertAgentsTranslations.actions.withdrawFromReview()}
          </MenuItem>
        ) : null}
        <MenuItem
          hasInitialFocus={!canEdit}
          onClick={openEvalTesting}
        >
          {expertAgentsTranslations.actions.evalTesting()}
        </MenuItem>
        <MenuItem onClick={openPlayWithAgent}>
          {expertAgentsTranslations.actions.play()}
        </MenuItem>
        <MenuItem
          isDisabled={!canEdit}
          onClick={() => {
            if (isDisabled || !canEdit || !skill) return;
            closeMenu();
            router.push(
              `/coworker-skills/${skill.skill_id}/edit?step=ownership`,
            );
          }}
        >
          {expertAgentsTranslations.actions.addOwners()}
        </MenuItem>
      </MuiMenu>
    </span>
  );
}

export function SkillsDashboard() {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [savedAgentNotice, setSavedAgentNotice] = useState<SavedAgentNotice>();
  const [drawerClosedAfterClone, setDrawerClosedAfterClone] = useState(false);
  const cloneMutation = useCloneExpertAgent(() =>
    setDrawerClosedAfterClone(true),
  );
  const { close, detailsUrl, listRef, open, skillId } =
    useAgentDrawerNavigation();
  const { access, canUsePolicy, isSuperAdmin, owns } = useCapabilityContext();
  const promotion = useSkillPromotion(() => {
    if (skillId) close();
  }, isSuperAdmin);
  useEffect(() => {
    setDrawerClosedAfterClone(false);
  }, [skillId]);
  const isValidSkillId = Boolean(skillId && isUuid(skillId));
  const detailsQuery = apiClient.skills.useGet(
    { skillId: isValidSkillId ? skillId! : "" },
    { enabled: isValidSkillId, retry: false },
  );
  const detailsUnavailable =
    !isValidSkillId ||
    (detailsQuery.error instanceof StudioApiError &&
      [403, 404].includes(detailsQuery.error.status));
  const selectedSkill =
    isValidSkillId && !detailsQuery.isError ? detailsQuery.data : undefined;
  const categoriesQuery = apiClient.skills.useListCategories({
    staleTime: 5 * 60 * 1000,
  });
  useAuthContext();

  useEffect(() => {
    const agentName = searchParams.get("agent-name");
    if (!agentName) return;

    const agentId = searchParams.get("id") ?? undefined;
    setSavedAgentNotice((currentNotice) =>
      currentNotice?.name === agentName && currentNotice.id === agentId
        ? currentNotice
        : { id: agentId, name: agentName },
    );
    const nextParams = new URLSearchParams(searchParams.toString());
    nextParams.delete("agent-name");
    nextParams.delete("id");
    const nextUrl = nextParams.toString()
      ? `${pathname}?${nextParams.toString()}`
      : pathname;
    router.replace(nextUrl);
  }, [pathname, router, searchParams]);

  const canEditSkill = useCallback(
    (skill: SkillResponse) =>
      isSkillStatusEditable(skill.status) && canEditSkillByScope(access, skill),
    [access],
  );

  const canCloneSkill = useCallback(
    (skill: SkillResponse) =>
      isCloneableSkill(skill) &&
      (isSuperAdmin
        ? canUsePolicy("skill:edit")
        : canEditSkillByScope(access, skill)),
    [access, canUsePolicy, isSuperAdmin],
  );

  const onEditSelectedSkill = useCallback(() => {
    if (!selectedSkill) return;

    router.push(`/coworker-skills/${selectedSkill.skill_id}/edit`);
  }, [router, selectedSkill]);

  const canEditSelectedSkill =
    selectedSkill && !detailsQuery.isFetching
      ? canEditSkill(selectedSkill) &&
        parseSkillStatus(selectedSkill) !== "pending"
      : false;
  const canUseDrawerActions = Boolean(
    selectedSkill && !detailsQuery.isFetching,
  );
  const isSelectedSkillDeactivated = Boolean(
    selectedSkill && isDeactivatedSkill(selectedSkill),
  );
  const onEvalTestingSelectedSkill = () => {
    if (canUseDrawerActions) router.push("/datasets");
  };
  const onPlayWithSelectedSkill = () => {
    if (canUseDrawerActions && selectedSkill)
      router.push(
        `/play?skillId=${encodeURIComponent(selectedSkill.skill_id)}`,
      );
  };

  const columns = useMemo<ListingColumn<SkillResponse>[]>(
    () => [
      {
        accessor: (skill) => skill.skill_name,
        header: expertAgentsTranslations.columns.name(),
        sortLabel: expertAgentsTranslations.sortLabels.name(),
        id: "name",
        ...columnSizes.name,
        renderCell: (skill) => (
          <Link
            href={detailsUrl(skill.skill_id)}
            onClick={(event) => open(event, skill.skill_id)}
          >
            {skill.skill_name}
          </Link>
        ),
        sortValue: (skill) => skill.skill_name,
      },
      {
        accessor: (skill) => getSkillStatus(skill),
        header: expertAgentsTranslations.columns.status(),
        sortLabel: expertAgentsTranslations.sortLabels.status(),
        id: "status",
        ...columnSizes.status,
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
        accessor: (skill) => skill.skill_description,
        header: expertAgentsTranslations.columns.description(),
        sortLabel: expertAgentsTranslations.sortLabels.description(),
        id: "description",
        ...columnSizes.description,
        renderCell: (skill) => (
          <SkillDescriptionCell description={skill.skill_description} />
        ),
        sortValue: (skill) => skill.skill_description,
      },
      {
        accessor: (skill) => getSkillCategory(skill),
        header: expertAgentsTranslations.columns.category(),
        sortLabel: expertAgentsTranslations.sortLabels.category(),
        id: "category",
        ...columnSizes.category,
        renderCell: (skill) =>
          skill.category_display_name?.trim() || skill.category_name?.trim()
            ? getSkillCategory(skill)
            : expertAgentsTranslations.common.categoryPlaceholder(),
        sortValue: (skill) => getSkillCategory(skill),
      },
      {
        accessor: (skill) => getOwnerSummary(skill).ownerName,
        header: expertAgentsTranslations.columns.owner(),
        sortLabel: expertAgentsTranslations.sortLabels.owner(),
        id: "owner",
        ...columnSizes.owner,
        renderCell: (skill) => <SkillOwnerCell skill={skill} />,
        sortValue: (skill) => getOwnerSummary(skill).ownerName,
      },
      {
        accessor: (skill) => skill.updated_at,
        header: expertAgentsTranslations.columns.lastEditTime(),
        sortLabel: expertAgentsTranslations.sortLabels.lastEditTime(),
        id: "updatedAt",
        ...columnSizes.updatedAt,
        renderCell: (skill) => formatDate(skill.updated_at),
        sortValue: (skill) => getDateTime(skill.updated_at),
      },
      {
        enableSorting: false,
        header: "",
        id: "actions",
        ...columnSizes.actions,
        renderCell: (skill) => (
          <ExpertAgentActionsMenu
            cloneMutation={cloneMutation}
            promotion={promotion}
            canClone={canCloneSkill(skill)}
            canDeactivate={
              isSuperAdmin ||
              (canEditSkillByScope(access, skill) &&
                owns("skill", skill.skill_id))
            }
            canEdit={canEditSkill(skill)}
            canPromote={canEditSkillByScope(access, skill)}
            isSuperAdmin={isSuperAdmin}
            skill={skill}
          />
        ),
      },
    ],
    [
      access,
      isSuperAdmin,
      canCloneSkill,
      canEditSkill,
      detailsUrl,
      open,
      cloneMutation,
      promotion,
    ],
  );

  const filters = (rows: SkillResponse[]): ListingFilter<SkillResponse>[] => {
    const categories = getCategoryFilterOptions(
      rows,
      categoriesQuery.data ?? [],
    );
    const dashboardStatus = searchParams.get("dashboardStatus");
    const statusFilter: ListingFilter<SkillResponse> =
      dashboardStatus && isKnownSkillStatus(dashboardStatus)
        ? {
            id: "dashboardStatus",
            label: expertAgentsTranslations.filters.status(),
            matcher: (skill, value) => {
              const selected = Array.isArray(value) ? value : [value];
              return selected.includes(getSkillStatus(skill));
            },
            options: getSkillStatusFilterOptions([dashboardStatus]),
            variant: "multi-select",
          }
        : {
            id: "status",
            label: expertAgentsTranslations.filters.status(),
            matcher: (skill, value) => {
              const selected = Array.isArray(value) ? value : [value];
              const status = getSkillStatus(skill);

              return selected.some(
                (selectedStatus) => selectedStatus === status,
              );
            },
            options: getSkillStatusFilterOptions(
              SKILL_LISTING_STATUS_FILTER_VALUES,
            ),
            variant: "multi-select",
          };

    return [
      statusFilter,
      {
        id: "category",
        label: expertAgentsTranslations.filters.category(),
        matcher: (skill, value) => {
          const selected = Array.isArray(value) ? value : [value];
          return selected.includes(getSkillCategory(skill));
        },
        options: categories.map((category) => ({
          label: category,
          value: category,
        })),
        variant: "multi-select",
      },
      {
        id: "owner",
        label: expertAgentsTranslations.filters.ownership(),
        matcher: (skill, value) => {
          const selected = Array.isArray(value) ? value : [value];
          return selected.includes("mine")
            ? owns("skill", skill.skill_id)
            : true;
        },
        options: [
          { label: expertAgentsTranslations.filters.all(), value: "all" },
          { label: expertAgentsTranslations.filters.mine(), value: "mine" },
        ],
        value: "mine",
        variant: "select",
      },
    ];
  };
  const startExpertAgentAction = useMemo(
    () => ({
      label: expertAgentsTranslations.page.create(),
      onClick: () => router.push("/coworker-skills/create"),
      isDisabled: !canUsePolicy("skill:create"),
    }),
    [canUsePolicy, router],
  );

  const savedDraftNotice = savedAgentNotice ? (
    <DismissibleCallout
      closeLabel={expertAgentsTranslations.page.closeSavedBanner()}
      onClose={() => setSavedAgentNotice(undefined)}
      role="status"
      severity="success"
      testId="expert-agent-saved-draft-notice"
    >
      <Paragraph>
        {expertAgentsTranslations.page.savedAsDraftPrefix()}
        {savedAgentNotice.id ? (
          <Link href={`/coworker-skills/${savedAgentNotice.id}/edit`}>
            {`"${savedAgentNotice.name}"`}
          </Link>
        ) : (
          `"${savedAgentNotice.name}"`
        )}
        {expertAgentsTranslations.page.savedAsDraftSuffix()}
      </Paragraph>
    </DismissibleCallout>
  ) : undefined;

  return (
    <div ref={listRef}>
      <ListingPageTemplate<SkillResponse, SkillResponse[]>
        columns={columns}
        density="comfortable"
        description={expertAgentsTranslations.page.description()}
        emptyState={{
          description: expertAgentsTranslations.page.emptyDescription(),
          primaryAction: startExpertAgentAction,
          title: expertAgentsTranslations.page.emptyTitle(),
        }}
        errorState={{
          description: expertAgentsTranslations.page.errorDescription(),
          title: expertAgentsTranslations.page.errorTitle(),
        }}
        filters={filters}
        getRowId={(skill) => skill.skill_id}
        noResultsState={{
          description: expertAgentsTranslations.page.noResultsDescription(),
          title: expertAgentsTranslations.page.noResultsTitle(),
        }}
        notice={
          promotion.hasSubmitError && !promotion.reviewId ? (
            <DismissibleCallout
              severity="error"
              role="alert"
              text={expertAgentsTranslations.actions.submitForReviewError()}
            />
          ) : promotion.collision?.status === "staging" ? (
            <DismissibleCallout
              closeLabel={expertAgentsTranslations.page.closeSavedBanner()}
              onClose={promotion.dismissCollision}
              severity="error"
              role="alert"
              title={expertAgentsTranslations.actions.stagingCollisionTitle()}
              linkText={expertAgentsTranslations.actions.runUtteranceCollision()}
              onLinkClick={() =>
                router.push(
                  `/coworker-skills/${promotion.collision?.skillId}/edit?step=set-utterances`,
                )
              }
            >
              {expertAgentsTranslations.actions.stagingCollisionText()}
              <br />
              {expertAgentsTranslations.actions.stagingCollisionContact()}{" "}
              {expertAgentsTranslations.drawer.failedSlackChannel()}{" "}
              <Link
                href={PLATFORM_SLACK_CHANNEL_URL}
                target="_blank"
                rel="noopener noreferrer"
              >
                {expertAgentsTranslations.drawer.failedSlackChannelName()}
              </Link>
            </DismissibleCallout>
          ) : promotion.collision?.status === "pending" ? (
            <DismissibleCallout
              closeLabel={expertAgentsTranslations.page.closeSavedBanner()}
              onClose={promotion.dismissCollision}
              severity="error"
              role="alert"
              title={expertAgentsTranslations.actions.submitCollisionTitle()}
            >
              {expertAgentsTranslations.actions.submitCollisionText()}
              <br />
              {expertAgentsTranslations.actions.submitCollisionContact()}{" "}
              {expertAgentsTranslations.drawer.failedSlackChannel()}{" "}
              <Link
                href={PLATFORM_SLACK_CHANNEL_URL}
                target="_blank"
                rel="noopener noreferrer"
              >
                {expertAgentsTranslations.drawer.failedSlackChannelName()}
              </Link>
            </DismissibleCallout>
          ) : promotion.cloneConflict ? (
            <DismissibleCallout
              closeLabel={expertAgentsTranslations.page.closeSavedBanner()}
              onClose={promotion.dismissCloneConflict}
              severity="error"
              role="alert"
              title={
                promotion.cloneConflict.status === "staging"
                  ? expertAgentsTranslations.actions.stagingCloneConflictTitle(
                      promotion.cloneConflict.skillName,
                    )
                  : expertAgentsTranslations.actions.submitCloneConflictTitle(
                      promotion.cloneConflict.skillName,
                    )
              }
              text={
                promotion.cloneConflict.status === "staging"
                  ? expertAgentsTranslations.actions.stagingCloneConflictText()
                  : expertAgentsTranslations.actions.submitCloneConflictText()
              }
            />
          ) : promotion.promotedSkill ? (
            <DismissibleCallout
              closeLabel={expertAgentsTranslations.page.closeSavedBanner()}
              onClose={promotion.dismissPromoted}
              severity="success"
              role="status"
              text={
                promotion.promotedSkill.status === "staging"
                  ? expertAgentsTranslations.actions.movedToStaging(
                      promotion.promotedSkill.name,
                    )
                  : expertAgentsTranslations.actions.submittedForReview(
                      promotion.promotedSkill.name,
                    )
              }
            />
          ) : promotion.hasDraftError && !promotion.draftId ? (
            <DismissibleCallout
              severity="error"
              role="alert"
              text={expertAgentsTranslations.actions.moveToDraftError()}
            />
          ) : cloneMutation.accessError ? (
            <DismissibleCallout
              severity="error"
              role="alert"
              title={expertAgentsTranslations.actions.cloneAccessError()}
              linkText={expertAgentsTranslations.drawer.retry()}
              onLinkClick={cloneMutation.retryAccess}
            />
          ) : cloneMutation.isRestoringAccess ? (
            <div
              role="status"
              aria-live="polite"
            >
              <Paragraph>
                {expertAgentsTranslations.actions.cloneOpening()}
              </Paragraph>
            </div>
          ) : (
            savedDraftNotice
          )
        }
        pagination={{ pageSize: 10 }}
        primaryAction={startExpertAgentAction}
        search={{
          label: expertAgentsTranslations.page.searchLabel(),
        }}
        secondaryActions={[
          {
            isHidden: !canManageReviewers(access),
            label: expertAgentsTranslations.reviewers.manage(),
            onClick: () => router.push("/coworker-skills/reviewers"),
          },
          {
            isHidden: true,
            label: expertAgentsTranslations.actions.generate(),
            onClick: () => router.push("/coworker-skills/generate"),
          },
        ]}
        source={{
          selectRows: (data) => data,
          type: "query",
          useList: (options) => apiClient.skills.useList(options as never),
        }}
        title={(rows) => expertAgentsTranslations.page.title(rows.length)}
      />

      <Toaster
        position="bottom-left"
        richColors
      />

      <Dialog
        isOpen={Boolean(cloneMutation.sourceId)}
        title={expertAgentsTranslations.actions.cloneTitle()}
        onClose={cloneMutation.cancel}
        primaryCallToActionComponent={
          <Button
            id="expert-agent-confirm-clone"
            label={
              cloneMutation.isPending
                ? undefined
                : expertAgentsTranslations.actions.confirmClone()
            }
            ariaLabel={
              cloneMutation.isPending
                ? expertAgentsTranslations.actions.cloning()
                : undefined
            }
            startIcon={
              cloneMutation.isPending ? <CircularProgress /> : undefined
            }
            variant="primary"
            isDisabled={cloneMutation.isBusy}
            onClick={cloneMutation.confirm}
          />
        }
        secondaryCallToActionComponent={
          <Button
            label={expertAgentsTranslations.actions.cancel()}
            variant="secondary"
            isDisabled={cloneMutation.isPending}
            onClick={cloneMutation.cancel}
          />
        }
      >
        <Box
          sx={expertAgentsBrowseStyles.visuallyHidden}
          role="status"
          aria-live="polite"
        >
          {cloneMutation.isPending
            ? expertAgentsTranslations.actions.cloning()
            : ""}
        </Box>
        <Paragraph>
          {expertAgentsTranslations.actions.cloneDescription()}
        </Paragraph>
        {cloneMutation.notice ? (
          <DismissibleCallout
            severity="error"
            role="alert"
            text={expertAgentsTranslations.actions.cloneError()}
          />
        ) : null}
      </Dialog>
      <Dialog
        isOpen={Boolean(promotion.stagingId)}
        title={expertAgentsTranslations.actions.moveToStagingTitle()}
        onClose={promotion.cancel}
        primaryCallToActionComponent={
          <Button
            id="expert-agent-confirm-move-to-staging"
            label={
              promotion.isCheckingCollisions
                ? expertAgentsTranslations.actions.checkingCollisions()
                : expertAgentsTranslations.actions.confirmMoveToStaging()
            }
            startIcon={
              promotion.isCheckingCollisions ? <CircularProgress /> : undefined
            }
            variant="primary"
            isDisabled={promotion.isPending || promotion.isCheckingCollisions}
            onClick={() => void promotion.confirmMoveToStaging()}
          />
        }
        secondaryCallToActionComponent={
          <Button
            label={expertAgentsTranslations.actions.cancel()}
            variant="secondary"
            isDisabled={promotion.isPending}
            onClick={promotion.cancel}
          />
        }
      >
        <Box
          role="status"
          aria-live="polite"
        >
          <Paragraph>
            {promotion.isCheckingCollisions
              ? expertAgentsTranslations.actions.checkingCollisionsDescription()
              : expertAgentsTranslations.actions.moveToStagingDescription()}
          </Paragraph>
        </Box>
        {promotion.hasError ? (
          <DismissibleCallout
            severity="error"
            role="alert"
            text={expertAgentsTranslations.actions.moveToStagingError()}
          />
        ) : null}
      </Dialog>
      <Dialog
        isOpen={Boolean(promotion.reviewId)}
        title={expertAgentsTranslations.actions.submitForReviewTitle()}
        onClose={promotion.cancel}
        primaryCallToActionComponent={
          <Button
            id="expert-agent-confirm-submit-for-review"
            label={
              promotion.isCheckingCollisions
                ? expertAgentsTranslations.actions.checkingCollisions()
                : expertAgentsTranslations.actions.confirmSubmitForReview()
            }
            startIcon={
              promotion.isCheckingCollisions ? <CircularProgress /> : undefined
            }
            variant="primary"
            isDisabled={promotion.isPending || promotion.isCheckingCollisions}
            onClick={() => void promotion.confirmSubmitForReview()}
          />
        }
        secondaryCallToActionComponent={
          <Button
            label={expertAgentsTranslations.actions.cancel()}
            variant="secondary"
            isDisabled={promotion.isPending || promotion.isCheckingCollisions}
            onClick={promotion.cancel}
          />
        }
      >
        <Box
          role="status"
          aria-live="polite"
        >
          <Paragraph>
            {promotion.isCheckingCollisions
              ? expertAgentsTranslations.actions.checkingCollisionsDescription()
              : expertAgentsTranslations.actions.submitForReviewDescription()}
          </Paragraph>
        </Box>
        {promotion.hasSubmitError ? (
          <DismissibleCallout
            severity="error"
            role="alert"
            text={expertAgentsTranslations.actions.submitForReviewError()}
          />
        ) : null}
      </Dialog>
      <Dialog
        isOpen={Boolean(promotion.draftId)}
        title={expertAgentsTranslations.actions.moveToDraftTitle()}
        onClose={promotion.cancel}
        primaryCallToActionComponent={
          <Button
            id="expert-agent-confirm-move-to-draft"
            label={expertAgentsTranslations.actions.confirmMoveToDraft()}
            variant="primary"
            isDisabled={promotion.isPending}
            onClick={promotion.confirmMoveToDraft}
          />
        }
        secondaryCallToActionComponent={
          <Button
            label={expertAgentsTranslations.actions.cancel()}
            variant="secondary"
            isDisabled={promotion.isPending}
            onClick={promotion.cancel}
          />
        }
      >
        <Paragraph>
          {expertAgentsTranslations.actions.moveToDraftDescription()}
        </Paragraph>
        {promotion.hasDraftError ? (
          <DismissibleCallout
            severity="error"
            role="alert"
            text={expertAgentsTranslations.actions.moveToDraftError()}
          />
        ) : null}
      </Dialog>
      <Dialog
        isOpen={Boolean(promotion.adminRequest)}
        title={
          promotion.adminRequest?.kind === "deactivate"
            ? expertAgentsTranslations.actions.deactivateTitle()
            : expertAgentsTranslations.actions.withdrawTitle()
        }
        onClose={promotion.cancelAdminAction}
        primaryCallToActionComponent={
          <Button
            id="expert-agent-confirm-admin-action"
            label={
              promotion.adminRequest?.kind === "deactivate"
                ? expertAgentsTranslations.actions.deactivateConfirm()
                : expertAgentsTranslations.actions.withdrawConfirm()
            }
            variant={
              promotion.adminRequest?.kind === "deactivate"
                ? "danger"
                : "primary"
            }
            isDisabled={promotion.isAdminPending}
            onClick={promotion.confirmAdminAction}
          />
        }
        secondaryCallToActionComponent={
          <Button
            label={expertAgentsTranslations.actions.cancel()}
            variant="secondary"
            isDisabled={promotion.isAdminPending}
            onClick={promotion.cancelAdminAction}
          />
        }
      >
        <Paragraph>
          {promotion.adminRequest?.kind === "deactivate"
            ? expertAgentsTranslations.actions.deactivateDescription()
            : expertAgentsTranslations.actions.withdrawDescription()}
        </Paragraph>
        {promotion.adminError ? (
          <DismissibleCallout
            severity="error"
            role="alert"
            text={promotion.adminError}
          />
        ) : null}
      </Dialog>
      <GlobalStyles styles={expertAgentsBrowseStyles.drawerFooter} />
      <ResourceDetailsDrawer<unknown, SkillResponse, SkillResponse>
        subtitle={(state) =>
          !state.isError &&
          state.data?.source_skill_id &&
          state.data.source_skill_name ? (
            <CloneOrigin skill={state.data} />
          ) : null
        }
        emptyState={skillId ? undefined : <></>}
        isOpen={Boolean(skillId) && !drawerClosedAfterClone}
        loadingState={<ExpertAgentDrawerSkeleton />}
        onClose={close}
        primaryAction={
          selectedSkill && parseSkillStatus(selectedSkill) === "draft"
            ? {
                isDisabled:
                  !canUseDrawerActions ||
                  !canEditSelectedSkill ||
                  promotion.isPending,
                label: expertAgentsTranslations.actions.moveToStaging(),
                onClick: () => {
                  if (!canUseDrawerActions || !canEditSelectedSkill) return;
                  promotion.requestMoveToStaging(selectedSkill.skill_id);
                },
              }
            : selectedSkill && parseSkillStatus(selectedSkill) === "staging"
              ? {
                  isDisabled:
                    !canUseDrawerActions ||
                    !canEditSkillByScope(access, selectedSkill) ||
                    promotion.isPending,
                  label: expertAgentsTranslations.actions.submitForReview(),
                  onClick: () => {
                    if (
                      !canUseDrawerActions ||
                      !canEditSkillByScope(access, selectedSkill)
                    )
                      return;
                    promotion.requestSubmitForReview(selectedSkill.skill_id);
                  },
                }
              : selectedSkill && parseSkillStatus(selectedSkill) === "pending"
                ? {
                    isDisabled:
                      !canUseDrawerActions ||
                      (!isSuperAdmin &&
                        !canEditSkillByScope(access, selectedSkill)),
                    label:
                      expertAgentsTranslations.actions.withdrawFromReview(),
                    onClick: () => {
                      if (
                        !canUseDrawerActions ||
                        (!isSuperAdmin &&
                          !canEditSkillByScope(access, selectedSkill))
                      )
                        return;
                      promotion.requestAdminAction(
                        "withdraw",
                        selectedSkill.skill_id,
                      );
                    },
                  }
                : selectedSkill && isCloneableSkill(selectedSkill)
                  ? {
                      isDisabled:
                        !canUseDrawerActions ||
                        !canCloneSkill(selectedSkill) ||
                        cloneMutation.isBusy,
                      label: expertAgentsTranslations.actions.clone(),
                      onClick: () => {
                        if (
                          !canUseDrawerActions ||
                          !canCloneSkill(selectedSkill) ||
                          cloneMutation.isBusy
                        )
                          return;
                        cloneMutation.requestClone(selectedSkill.skill_id);
                      },
                    }
                  : {
                      isDisabled: true,
                      isHidden: isSelectedSkillDeactivated,
                      label: expertAgentsTranslations.actions.submitForReview(),
                    }
        }
        errorState={() => (
          <DismissibleCallout
            role="alert"
            severity="error"
            title={expertAgentsTranslations.drawer.unavailableTitle()}
            text={
              detailsUnavailable
                ? expertAgentsTranslations.drawer.unavailableText()
                : expertAgentsTranslations.drawer.loadError()
            }
            linkText={
              !detailsUnavailable
                ? expertAgentsTranslations.drawer.retry()
                : undefined
            }
            onLinkClick={
              !detailsUnavailable
                ? () => void detailsQuery.refetch()
                : undefined
            }
          />
        )}
        renderDetails={(skill) =>
          skillId ? (
            <ExpertAgentDrawerDetails
              key={skillId}
              skill={skill}
            />
          ) : null
        }
        secondaryActionComponent={
          <ExpertAgentDrawerMenu
            cloneMutation={cloneMutation}
            promotion={promotion}
            key={skillId}
            skill={selectedSkill ?? undefined}
            canClone={Boolean(
              canUseDrawerActions &&
              selectedSkill &&
              canCloneSkill(selectedSkill),
            )}
            isDisabled={!canUseDrawerActions || isSelectedSkillDeactivated}
            canEdit={canEditSelectedSkill}
            canPromote={Boolean(
              canUseDrawerActions &&
              selectedSkill &&
              canEditSkillByScope(access, selectedSkill),
            )}
            isSuperAdmin={isSuperAdmin}
            onEdit={onEditSelectedSkill}
            isPendingReview={Boolean(
              selectedSkill && parseSkillStatus(selectedSkill) === "pending",
            )}
            onEvalTesting={onEvalTestingSelectedSkill}
            onPlayWithAgent={onPlayWithSelectedSkill}
          />
        }
        tertiaryAction={{
          label: expertAgentsTranslations.actions.cancel(),
          onClick: close,
        }}
        source={{
          data: selectedSkill,
          type: "data",
          isError:
            Boolean(skillId) && (detailsUnavailable || detailsQuery.isError),
          isLoading: isValidSkillId && detailsQuery.isLoading,
          isFetching: isValidSkillId && detailsQuery.isFetching,
          refetch: detailsQuery.refetch,
        }}
        title={(state) =>
          state.data?.skill_name ??
          expertAgentsTranslations.drawer.titleFallback()
        }
        size="lg"
        width={expertAgentsBrowseStyles.drawer.width}
      />
    </div>
  );
}
