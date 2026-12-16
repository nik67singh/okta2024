"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type RefObject,
} from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { format } from "date-fns";
import { ArrowLeft, ArrowRight, Bot, Menu, Plus, Send } from "lucide-react";
import {
  Banner,
  Box,
  Button as OdysseyButton,
  SearchField,
  Toast,
  ToastStack,
} from "@okta/odyssey-react-mui";
import { ChatIcon, CopyIcon } from "@okta/odyssey-react-mui/icons";
import {
  BorderColorControl,
  BorderRadiusMain,
  BorderRadiusOuter,
  HueNeutral50,
  HueNeutral300,
  HueNeutral700,
  HueNeutralWhite,
  Spacing1,
  Spacing2,
  Spacing3,
  Spacing4,
  TypographyColorBody,
  TypographyColorHeading,
  TypographyColorSubordinate,
  TypographyFamilyBody,
  TypographyFamilyHeading,
  TypographyLineHeightHeading5,
  TypographyLineHeightBody,
  TypographySizeBody,
  TypographySizeHeading5,
  TypographySizeSubordinate,
  TypographyWeightBody,
  TypographyWeightHeading,
} from "@okta/odyssey-design-tokens";
import {
  Conversation,
  ChatHistoryNavigation,
  normalizeHitlForm,
  type FeedbackAgentOption,
  type ChatHistoryNavigationEntry,
  type Message,
  type MessageFeedback,
} from "@okta-one/conversation";
import { ListingDataViewFrame } from "@/components/common/listing/molecules/ListingDataViewFrame";
import { PlainTextTooltip } from "@/components/common/listing";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TooltipIconButton } from "@/components/ui/tooltip-icon-button";
import {
  ConnectOktaResources,
  type ConnectOktaResourcesHandle,
  type Status as OktaOneConnectionStatus,
} from "@/features/connections/components/connect-okta-resources";
import {
  apiClient,
  StudioApiError,
  SubmitFeedbackRequestCategory,
  type SkillResponse,
} from "@/lib/apiClient";
import {
  isOktaOneAuthFailure,
  isOktaOneSessionMissing,
  oktaOneApi,
  type OktaOneHitlInterrupt,
  type OktaOneThread,
  type OktaOneThreadHistory,
} from "@/lib/oktaOneApi";
import { cn } from "@/lib/utils";
import { translate } from "@/locales/translator";
import { useCapabilityContext } from "@/providers/Capability";
import { useAuthContext } from "@/providers/Auth";
import { deactivatedSkillIds, isDeactivatedSkill } from "@/types/studio-status";
import { StudioLogo } from "@/components/sidebar/atoms/StudioLogo";
import { StudioUserFooter } from "@/components/sidebar/molecules/StudioUserFooter";
import {
  SkeletonShimmer,
  SUCCESS_TOAST_AUTO_DISMISS_MS,
} from "@/components/common/feedback";
import { SelectAgentsDrawer } from "./SelectAgentsDrawer";
import { ReviewerConversationSkeleton } from "./ReviewerChatSkeleton";

interface ChatHistoryEntry {
  id: string;
  threadId: string;
  title: string;
  titleStatus: OktaOneThread["title_status"];
  updatedAt: string;
  /** Skill ids pinned when the thread was created, persisted in thread
   * metadata — absent for threads created before this was tracked. */
  skillIds?: string[];
}

const TITLE_POLL_MS = 5000;
/** Give up waiting on okta-one's async title generation rather than polling
 * forever — the header falls back to a generic label past this point. */
const TITLE_POLL_TIMEOUT_MS = 30 * 1000;

const MISROUTED_REASON = translate(
  "studio.evalNew.playFeedback.reasonMisrouted",
);

const NEGATIVE_FEEDBACK_REASONS = [
  translate("studio.evalNew.playFeedback.reasonInaccurate"),
  translate("studio.evalNew.playFeedback.reasonMissingContent"),
  translate("studio.evalNew.playFeedback.reasonSlowOrBuggy"),
  MISROUTED_REASON,
];

function PlayHistorySkeleton() {
  return (
    <div
      className="flex flex-col gap-5 px-4 py-3"
      role="status"
      aria-label="Loading chat history"
      data-testid="play-history-loading"
    >
      {Array.from({ length: 5 }, (_, index) => (
        <div
          className="flex flex-col gap-2"
          key={index}
        >
          <SkeletonShimmer
            width={index % 2 === 0 ? "78%" : "62%"}
            height={17}
          />
          <SkeletonShimmer
            width={index % 2 === 0 ? "92%" : "84%"}
            height={14}
          />
        </div>
      ))}
    </div>
  );
}

/**
 * Reviewer chat covers skills that are ready for SME testing. When an active
 * skill has a staging clone, the staging version replaces its active source in
 * the routing pool so two versions of the same skill do not compete.
 */
export function getReviewerTestableSkills(
  skills: SkillResponse[],
): SkillResponse[] {
  const eligibleSkills = skills.filter((skill) =>
    ["active", "staging"].includes(
      skill.status?.trim().toLowerCase() ?? "draft",
    ),
  );
  const supersededActiveSkillIds = new Set(
    eligibleSkills
      .filter(
        (skill) =>
          skill.status?.trim().toLowerCase() === "staging" &&
          skill.source_skill_id,
      )
      .map((skill) => skill.source_skill_id),
  );

  return eligibleSkills.filter(
    (skill) => !supersededActiveSkillIds.has(skill.skill_id),
  );
}

// Maps each fixed reason shown in the widget to the category literal
// Studio's /api/eval/feedback endpoint requires — see SubmitFeedbackRequestCategory.
const FEEDBACK_REASON_TO_CATEGORY: Record<
  string,
  SubmitFeedbackRequestCategory
> = {
  [translate("studio.evalNew.playFeedback.reasonInaccurate")]:
    SubmitFeedbackRequestCategory.inaccurate,
  [translate("studio.evalNew.playFeedback.reasonMissingContent")]:
    SubmitFeedbackRequestCategory.missing_content,
  [translate("studio.evalNew.playFeedback.reasonSlowOrBuggy")]:
    SubmitFeedbackRequestCategory.slow_or_buggy,
  [MISROUTED_REASON]: SubmitFeedbackRequestCategory.misrouted,
};

/** Appends a synthetic AI message carrying the pending HITL prompt — same
 * shape `frontend/src/app/actions.ts` already builds for the main chat app's
 * paused-thread case. `content` must stay non-empty (`interrupt.prompt`) —
 * `toConversationMessages` drops any message whose `content` is falsy. */
function interruptToMessage(interrupt: OktaOneHitlInterrupt): Message {
  return {
    id: `hitl-${crypto.randomUUID()}`,
    role: "ai",
    content: interrupt.prompt,
    timestamp: new Date().toISOString(),
    ...(interrupt.form && {
      hitl: {
        type: interrupt.type,
        title: "",
        summary: "",
        decisions: [],
        form: normalizeHitlForm(interrupt.form),
      },
    }),
  };
}

function toConversationMessages(
  history: OktaOneThreadHistory,
  interrupt?: OktaOneHitlInterrupt | null,
): Message[] {
  const messages = history.messages
    .filter((historyMessage) => historyMessage.content)
    .map((historyMessage) => ({
      id: historyMessage.id,
      role: historyMessage.role,
      content: historyMessage.content,
      timestamp: historyMessage.timestamp,
      ...(historyMessage.role === "ai" && historyMessage.thinking_steps?.length
        ? { thinking_steps: historyMessage.thinking_steps }
        : {}),
      ...(historyMessage.role === "ai" && historyMessage.routed_skill
        ? { routed_skill: historyMessage.routed_skill }
        : {}),
      ...(historyMessage.role === "ai" && historyMessage.routed_skills?.length
        ? { routed_skills: historyMessage.routed_skills }
        : {}),
      ...(historyMessage.role === "ai" && historyMessage.source_list?.length
        ? { source_list: historyMessage.source_list }
        : {}),
      ...(historyMessage.role === "ai" && historyMessage.feedback
        ? { feedback: historyMessage.feedback as MessageFeedback }
        : {}),
    }));
  return interrupt ? [...messages, interruptToMessage(interrupt)] : messages;
}

interface PlayWithAgentsProps {
  connection?: {
    controlRef: RefObject<ConnectOktaResourcesHandle | null>;
    status: OktaOneConnectionStatus;
  };
  experience?: "builder" | "reviewer";
}

function PlayWithAgentsContent({
  connection,
  experience = "builder",
  initialSkillId,
}: PlayWithAgentsProps & { initialSkillId?: string }) {
  const isReviewerExperience = experience === "reviewer";
  const { canUsePolicy } = useCapabilityContext();
  const { isAuthenticated, signIn, signOut, user } = useAuthContext();
  const canChat = canUsePolicy("chat:use");
  const pathname = usePathname();
  const threadPathPrefix = isReviewerExperience ? "/thread/" : "/play/thread/";
  const routedThreadId = pathname.startsWith(threadPathPrefix)
    ? pathname.slice(threadPathPrefix.length).split("/")[0] || null
    : null;
  const [localConnectionStatus, setLocalConnectionStatus] =
    useState<OktaOneConnectionStatus>("unknown");
  const [successToast, setSuccessToast] = useState<string | null>(null);
  const localConnectOktaResourcesRef = useRef<ConnectOktaResourcesHandle>(null);
  const connectOktaResourcesRef =
    connection?.controlRef ?? localConnectOktaResourcesRef;
  const connectionStatus = connection?.status ?? localConnectionStatus;
  const skillsQuery = apiClient.skills.useList();
  const skills = useMemo(() => skillsQuery.data ?? [], [skillsQuery.data]);
  // Whether each pinned agent's status is known. Until the list has loaded (or if it failed
  // with nothing cached) a restored pin cannot be checked, so nothing may be sent with it.
  const skillStatusesKnown = skillsQuery.data !== undefined;
  // SME-to-agent assignments are informational during Beta and must not limit
  // chat routing. Reviewers therefore use every lifecycle-eligible skill.
  const reviewerTestableSkills = useMemo(
    () => (isReviewerExperience ? getReviewerTestableSkills(skills) : []),
    [isReviewerExperience, skills],
  );
  const [storedSelectedSkillIds, setSelectedSkillIds] = useState<Set<string>>(
    () => new Set(initialSkillId ? [initialSkillId] : []),
  );
  // A selection restored from a thread's pinned skills, or seeded from the URL, can name an agent
  // that has been deactivated since. It must not be sent as a pin. Agents the loaded list does
  // not mention are kept, so a partial list cannot wipe a selection.
  const selectedSkillIds = useMemo(() => {
    const deactivated = deactivatedSkillIds(
      skillsQuery.data,
      storedSelectedSkillIds,
    );
    return deactivated.size === 0
      ? storedSelectedSkillIds
      : new Set(
          [...storedSelectedSkillIds].filter((id) => !deactivated.has(id)),
        );
  }, [skillsQuery.data, storedSelectedSkillIds]);
  // The skillId query param is trusted optimistically before the skills list
  // loads. Once it resolves, drop a stale/deleted/manually-typed id rather
  // than silently chatting against an agent that no longer exists.
  const hasValidatedInitialSkillId = useRef(false);
  useEffect(() => {
    if (
      !initialSkillId ||
      hasValidatedInitialSkillId.current ||
      !skillsQuery.data
    )
      return;
    hasValidatedInitialSkillId.current = true;
    // A deactivated agent is dropped like a deleted one: it cannot be used in Play.
    if (
      !skillsQuery.data.some(
        (skill) =>
          skill.skill_id === initialSkillId && !isDeactivatedSkill(skill),
      )
    )
      setSelectedSkillIds((current) => {
        const next = new Set(current);
        next.delete(initialSkillId);
        return next;
      });
  }, [initialSkillId, skillsQuery.data]);
  const [isSelectAgentsOpen, setIsSelectAgentsOpen] = useState(false);
  const [isMobileHistoryOpen, setIsMobileHistoryOpen] = useState(false);
  const [isHistoryCollapsed, setIsHistoryCollapsed] = useState(false);
  const [historyQuery, setHistoryQuery] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [message, setMessage] = useState("");
  const [isComposerFocused, setIsComposerFocused] = useState(false);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [activeConversationTitle, setActiveConversationTitle] = useState<
    string | null
  >(null);
  const [isSending, setIsSending] = useState(false);
  const [thinkingLabel, setThinkingLabel] = useState<string | undefined>();
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [isLoadingHistoryList, setIsLoadingHistoryList] = useState(false);
  const [hasLoadedHistoryList, setHasLoadedHistoryList] = useState(false);
  const [chatHistory, setChatHistory] = useState<ChatHistoryEntry[]>([]);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [conversationLoadError, setConversationLoadError] = useState<
    string | null
  >(null);
  const [titlePollTimedOut, setTitlePollTimedOut] = useState(false);
  const chatHistoryRef = useRef(chatHistory);
  const previousRoutedThreadIdRef = useRef(routedThreadId);
  const suppressedRoutedThreadIdRef = useRef<string | null>(null);
  const conversationLoadGenerationRef = useRef(0);
  const historyLoadInFlightRef = useRef(false);
  const historyLoadedSuccessfullyRef = useRef(false);
  const hydratedBuilderPinsRef = useRef(new Set<string>());
  const builderSelectionEditedThreadRef = useRef<string | null>(null);
  chatHistoryRef.current = chatHistory;

  useEffect(() => {
    const previousRoutedThreadId = previousRoutedThreadIdRef.current;
    previousRoutedThreadIdRef.current = routedThreadId;
    if (previousRoutedThreadId && !routedThreadId) {
      conversationLoadGenerationRef.current += 1;
      suppressedRoutedThreadIdRef.current = null;
      setMessages([]);
      setThreadId(null);
      setActiveConversationTitle(null);
      setConversationLoadError(null);
    } else if (
      routedThreadId &&
      routedThreadId !== suppressedRoutedThreadIdRef.current
    ) {
      suppressedRoutedThreadIdRef.current = null;
    }
  }, [routedThreadId]);

  useEffect(() => {
    if (!isReviewerExperience || !skillsQuery.data) return;
    setSelectedSkillIds(
      new Set(reviewerTestableSkills.map((skill) => skill.skill_id)),
    );
  }, [isReviewerExperience, reviewerTestableSkills, skillsQuery.data]);

  const loadChatHistory = useCallback(
    async ({ showLoading = true }: { showLoading?: boolean } = {}) => {
      if (historyLoadInFlightRef.current) return;
      historyLoadInFlightRef.current = true;
      if (showLoading) setIsLoadingHistoryList(true);
      try {
        const threads = (await oktaOneApi.threads({ limit: 50 })).threads;
        const sorted = [...threads].sort(
          (a, b) =>
            new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime(),
        );
        setChatHistory(
          sorted.map((thread) => ({
            id: thread.thread_id,
            threadId: thread.thread_id,
            title: thread.title,
            titleStatus: thread.title_status,
            updatedAt: thread.updated_at,
            skillIds: thread.metadata.pinned_skill_ids ?? undefined,
          })),
        );
        setHistoryError(null);
        historyLoadedSuccessfullyRef.current = true;
      } catch (error) {
        historyLoadedSuccessfullyRef.current = false;
        if (
          !isOktaOneSessionMissing(error) &&
          chatHistoryRef.current.length === 0
        ) {
          setHistoryError(
            error instanceof Error
              ? error.message
              : translate("studio.evalNew.playHistory.loadListError"),
          );
        }
      } finally {
        historyLoadInFlightRef.current = false;
        if (showLoading) setIsLoadingHistoryList(false);
        setHasLoadedHistoryList(true);
      }
    },
    [],
  );

  useEffect(() => {
    if (connectionStatus === "disconnected") return;
    if (connectionStatus === "unknown" && hasLoadedHistoryList) return;
    if (
      connectionStatus === "connected" &&
      historyLoadedSuccessfullyRef.current
    ) {
      return;
    }
    void loadChatHistory();
  }, [connectionStatus, hasLoadedHistoryList, loadChatHistory]);

  // Live-started conversations have no title until okta-one generates one
  // asynchronously (thread.title_status "pending" -> "ready"/"failed"). Poll
  // the thread list until this thread's title settles, then stop — never for
  // a history-restored conversation, which already has activeConversationTitle set.
  useEffect(() => {
    if (!threadId || activeConversationTitle) return;

    const initialEntry = chatHistoryRef.current.find(
      (entry) => entry.threadId === threadId,
    );
    if (initialEntry && initialEntry.titleStatus !== "pending") return;

    setTitlePollTimedOut(false);
    const deadline = Date.now() + TITLE_POLL_TIMEOUT_MS;
    let cancelled = false;

    const interval = setInterval(() => {
      void (async () => {
        await loadChatHistory({ showLoading: false });
        if (cancelled) return;

        const entry = chatHistoryRef.current.find(
          (candidate) => candidate.threadId === threadId,
        );
        if (entry && entry.titleStatus !== "pending") {
          clearInterval(interval);
        } else if (Date.now() > deadline) {
          clearInterval(interval);
          setTitlePollTimedOut(true);
        }
      })();
    }, TITLE_POLL_MS);

    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [threadId, activeConversationTitle, loadChatHistory]);

  const applySelectedSkills = (skillIds: Set<string>) => {
    builderSelectionEditedThreadRef.current = routedThreadId ?? threadId;
    setSelectedSkillIds(skillIds);
    setConversationLoadError(null);
  };

  const startNewConversation = () => {
    conversationLoadGenerationRef.current += 1;
    suppressedRoutedThreadIdRef.current = routedThreadId;
    setMessages([]);
    setMessage("");
    setThreadId(null);
    setActiveConversationTitle(null);
    setThinkingLabel(undefined);
    setIsLoadingHistory(false);
    setConversationLoadError(null);
    setTitlePollTimedOut(false);
    setIsMobileHistoryOpen(false);
    builderSelectionEditedThreadRef.current = null;
    if (!isReviewerExperience) setSelectedSkillIds(new Set());
    const newConversationPath = isReviewerExperience ? "/" : "/play";
    if (pathname !== newConversationPath) {
      window.history.pushState(null, "", newConversationPath);
    }
  };

  const loadConversation = useCallback(
    async (historyEntry: ChatHistoryEntry) => {
      if (isLoadingHistory || isSending) return;
      const loadGeneration = ++conversationLoadGenerationRef.current;

      setThreadId(historyEntry.threadId);
      setMessages([]);
      // Known pinned skills (persisted on the thread) restore the same
      // selection a fresh chat would have — the "N Agents" badge and correct
      // pins on any follow-up message. The header's main title is always the
      // conversation's own title, exactly like a live chat's header switches
      // to the generated title once ready rather than staying on agent names.
      // Legacy threads created before this was tracked leave the selection
      // empty, so the user can choose agents before continuing the same thread.
      if (isReviewerExperience) {
        setSelectedSkillIds(
          new Set(reviewerTestableSkills.map((skill) => skill.skill_id)),
        );
      } else {
        setSelectedSkillIds(new Set(historyEntry.skillIds ?? []));
        if (historyEntry.skillIds) {
          hydratedBuilderPinsRef.current.add(historyEntry.threadId);
        }
      }
      setActiveConversationTitle(
        historyEntry.titleStatus === "pending" ? null : historyEntry.title,
      );
      setIsLoadingHistory(true);
      setConversationLoadError(null);

      try {
        // getThreadInterrupt already maps "not paused" to null; any
        // other failure here is a real error and must reach this catch block
        // rather than being swallowed into "not paused", which would silently
        // show no AI reply and no error — the exact failure mode this flow
        // exists to prevent.
        const [history, interrupt] = await Promise.all([
          oktaOneApi.threadHistory(historyEntry.threadId),
          oktaOneApi.getThreadInterrupt(historyEntry.threadId),
        ]);
        if (loadGeneration !== conversationLoadGenerationRef.current) return;
        setMessages(toConversationMessages(history, interrupt));
        setConversationLoadError(null);
      } catch {
        if (loadGeneration !== conversationLoadGenerationRef.current) return;
        setConversationLoadError(
          translate("studio.evalNew.playChat.loadConversationError"),
        );
      } finally {
        if (loadGeneration === conversationLoadGenerationRef.current) {
          setIsLoadingHistory(false);
        }
      }
    },
    [isLoadingHistory, isReviewerExperience, isSending, reviewerTestableSkills],
  );

  useEffect(() => {
    if (
      connectionStatus !== "connected" ||
      !routedThreadId ||
      routedThreadId === suppressedRoutedThreadIdRef.current ||
      routedThreadId === threadId
    ) {
      return;
    }

    const historyEntry = chatHistory.find(
      (entry) => entry.threadId === routedThreadId,
    );
    void loadConversation(
      historyEntry ?? {
        id: routedThreadId,
        threadId: routedThreadId,
        title: translate("studio.evalNew.playChatToolbar.untitledConversation"),
        titleStatus: "pending",
        updatedAt: new Date().toISOString(),
      },
    );
  }, [
    chatHistory,
    connectionStatus,
    loadConversation,
    routedThreadId,
    threadId,
  ]);

  // A direct URL no longer waits for the sidebar list before loading messages.
  // When that independent list arrives, enrich the already-open thread with its
  // title and persisted Builder pins without fetching the conversation again.
  useEffect(() => {
    if (!routedThreadId || threadId !== routedThreadId) return;
    const historyEntry = chatHistory.find(
      (entry) => entry.threadId === routedThreadId,
    );
    if (!historyEntry) return;
    if (historyEntry.titleStatus !== "pending") {
      setActiveConversationTitle(historyEntry.title);
    }
    if (
      !isReviewerExperience &&
      historyEntry.skillIds &&
      !hydratedBuilderPinsRef.current.has(routedThreadId) &&
      builderSelectionEditedThreadRef.current !== routedThreadId
    ) {
      setSelectedSkillIds(new Set(historyEntry.skillIds));
    }
    if (!isReviewerExperience) {
      hydratedBuilderPinsRef.current.add(routedThreadId);
    }
  }, [chatHistory, isReviewerExperience, routedThreadId, threadId]);

  // Streams a turn (a new message, a HITL decision, or a HITL form submit —
  // all resolve the same way), appends `optimisticMessage` first, then
  // refreshes from `threadHistory` + `getThreadInterrupt` once the stream
  // closes. A paused run never produces a new AI history row, so checking
  // for a pending interrupt after every turn is what lets a HITL-gated
  // skill's prompt actually render instead of the chat going silently idle.
  const runTurn = useCallback(
    async (
      activeThreadId: string,
      streamBody: {
        message: string;
        pinned_skill_ids?: string[];
        form_values?: Record<string, string>;
      },
      optimisticMessage: Message,
    ) => {
      setMessages((current) => [...current, optimisticMessage]);
      setIsSending(true);

      try {
        const stream = isReviewerExperience
          ? oktaOneApi.streamReviewerRun(activeThreadId, {
              message: streamBody.message,
              ...(streamBody.form_values
                ? { form_values: streamBody.form_values }
                : {}),
            })
          : oktaOneApi.streamRun(activeThreadId, streamBody);
        for await (const label of stream) {
          setThinkingLabel(label);
        }
        // getThreadInterrupt already maps "not paused" to null; any
        // other failure must reach the catch block below rather than being
        // swallowed into "not paused" here.
        const [history, interrupt] = await Promise.all([
          oktaOneApi.threadHistory(activeThreadId),
          oktaOneApi.getThreadInterrupt(activeThreadId),
        ]);
        setMessages(toConversationMessages(history, interrupt));
        void loadChatHistory({ showLoading: false });
      } catch (error) {
        const authFailed = isOktaOneAuthFailure(error);
        if (authFailed) connectOktaResourcesRef.current?.markDisconnected();
        const errorContent = authFailed
          ? "Not connected to Okta One. Reconnect, then try again."
          : `Error: ${error instanceof Error ? error.message : "Unknown error"}`;
        setMessages((current) => [
          ...current,
          {
            id: crypto.randomUUID(),
            role: "error",
            content: errorContent,
            timestamp: new Date().toISOString(),
          },
        ]);
      } finally {
        setIsSending(false);
        setThinkingLabel(undefined);
      }
    },
    [isReviewerExperience, loadChatHistory],
  );

  const sendMessage = async () => {
    const content = message.trim();
    if (
      !canChat ||
      !skillStatusesKnown ||
      !canStartOrContinueChat ||
      !content ||
      selectedSkillIds.size === 0 ||
      connectionStatus !== "connected" ||
      isSending
    ) {
      return;
    }

    setMessage("");
    const activeThreadId = threadId
      ? threadId
      : isReviewerExperience
        ? (await oktaOneApi.createReviewerThread(content)).thread_id
        : (await oktaOneApi.createThread(content, Array.from(selectedSkillIds)))
            .thread_id;
    if (!threadId) {
      setThreadId(activeThreadId);
      window.history.pushState(
        null,
        "",
        `${isReviewerExperience ? "/thread" : "/play/thread"}/${encodeURIComponent(activeThreadId)}`,
      );
    }

    await runTurn(
      activeThreadId,
      { message: content, pinned_skill_ids: Array.from(selectedSkillIds) },
      {
        id: crypto.randomUUID(),
        role: "human",
        content,
        timestamp: new Date().toISOString(),
      },
    );
  };

  // HITL resume handlers passed to `<Conversation>` — called by `HitlFormCard`
  // when the user answers a pending `clarification`/`ask_user`/`tool_approval`
  // prompt. Matches the `onDecision(decision, displayText)` /
  // `onSubmitForm(values, displayText, actionValue)` contract `HitlFormCard`
  // already calls, and the same resume shape `frontend/`'s chat app uses.
  const handleHitlDecision = (decision: string, displayText?: string) => {
    if (!threadId || !skillStatusesKnown) return;
    void runTurn(
      threadId,
      { message: decision, pinned_skill_ids: Array.from(selectedSkillIds) },
      {
        id: crypto.randomUUID(),
        role: "human",
        content: displayText ?? decision,
        timestamp: new Date().toISOString(),
      },
    );
  };

  const handleHitlFormSubmit = (
    values: Record<string, string>,
    displayText: string,
    actionValue?: string,
  ) => {
    if (!threadId || !skillStatusesKnown) return;
    void runTurn(
      threadId,
      {
        message: actionValue ?? "",
        form_values: values,
        pinned_skill_ids: Array.from(selectedSkillIds),
      },
      {
        id: crypto.randomUUID(),
        role: "human",
        content: displayText,
        timestamp: new Date().toISOString(),
      },
    );
  };

  const handleCopyThreadId = async () => {
    if (!threadId) return;
    await navigator.clipboard.writeText(threadId);
    setSuccessToast(
      translate("studio.evalNew.playChatToolbar.copyThreadIdSuccess"),
    );
  };

  const selectedSkillNames = skills
    .filter((skill) => selectedSkillIds.has(skill.skill_id))
    .map((skill) => skill.skill_name);
  const feedbackAgentOptions: FeedbackAgentOption[] = skills.map((skill) => ({
    id: skill.skill_id,
    name: skill.skill_name,
  }));
  const reviewerHasTestableSkills = reviewerTestableSkills.length > 0;
  const canStartOrContinueChat =
    !isReviewerExperience || reviewerHasTestableSkills;
  const canSend =
    canChat &&
    skillStatusesKnown &&
    canStartOrContinueChat &&
    connectionStatus === "connected" &&
    selectedSkillIds.size > 0 &&
    message.trim().length > 0 &&
    !isSending &&
    !conversationLoadError &&
    !isLoadingHistory;
  const isAwaitingRoutedConversation = Boolean(
    routedThreadId &&
    routedThreadId !== threadId &&
    connectionStatus !== "disconnected" &&
    !conversationLoadError,
  );
  const isPlayHistoryLoading =
    !isReviewerExperience &&
    connectionStatus !== "disconnected" &&
    (!hasLoadedHistoryList || isLoadingHistoryList);
  // Navigation, skills and connection checks load independently. Only block the
  // conversation surface when a URL-selected conversation itself is pending.
  const isChatLoading = Boolean(
    routedThreadId &&
    canChat &&
    (connectionStatus === "unknown" ||
      isAwaitingRoutedConversation ||
      isLoadingHistory),
  );
  // A direct thread route must use the final thread layout immediately. The
  // history request populates threadId later, but changing header padding at
  // that point makes the loading skeleton visibly jump down.
  const hasThreadContext = Boolean(threadId || routedThreadId);
  const initialSkillsError =
    !isReviewerExperience && skillsQuery.isError && !skillsQuery.data
      ? translate("studio.evalNew.playChat.loadSkillsError")
      : null;
  const playLoadError = !isReviewerExperience
    ? (conversationLoadError ??
      initialSkillsError ??
      (historyError
        ? translate("studio.evalNew.playChat.loadHistoryError")
        : null))
    : null;

  const liveEntry = chatHistory.find((entry) => entry.threadId === threadId);
  const threadUpdatedAtLabel = liveEntry
    ? translate("studio.evalNew.smeChat.lastUpdated", {
        date: format(new Date(liveEntry.updatedAt), "MM/dd/yyyy"),
      })
    : null;
  const isGeneratingConversationTitle = Boolean(
    threadId &&
    !activeConversationTitle &&
    (!liveEntry || liveEntry.titleStatus === "pending") &&
    !titlePollTimedOut,
  );

  let conversationTitle: string | null;
  if (activeConversationTitle) {
    conversationTitle = activeConversationTitle;
  } else if (threadId) {
    if (liveEntry && liveEntry.titleStatus !== "pending") {
      conversationTitle = liveEntry.title;
    } else if (titlePollTimedOut) {
      conversationTitle = translate(
        "studio.evalNew.playChatToolbar.untitledConversation",
      );
    } else {
      conversationTitle = null;
    }
  } else {
    conversationTitle =
      !isReviewerExperience && selectedSkillNames.length > 0
        ? translate("studio.evalNew.playHistory.newChat")
        : null;
  }
  const agentCountLabel =
    !isReviewerExperience && selectedSkillNames.length > 0
      ? translate(
          threadId
            ? "studio.evalNew.playChatToolbar.selectedAgentsCount"
            : "studio.evalNew.playChatToolbar.selectedAgentsCountNewChat",
          {
            count: selectedSkillNames.length,
            agentWord: translate(
              selectedSkillNames.length === 1
                ? "studio.evalNew.playHistory.agentWordSingular"
                : "studio.evalNew.playHistory.agentWordPlural",
            ),
          },
        )
      : null;

  const reviewerHistoryEntries: ChatHistoryNavigationEntry[] = chatHistory.map(
    (historyEntry) => ({
      id: historyEntry.id,
      title: historyEntry.title,
      subtitle: translate("studio.evalNew.smeChat.lastUpdated", {
        date: format(new Date(historyEntry.updatedAt), "MMM d"),
      }),
    }),
  );
  const historySearchTerms = historyQuery
    .trim()
    .toLocaleLowerCase()
    .split(/\s+/)
    .filter(Boolean);
  const visiblePlayHistory =
    historySearchTerms.length === 0
      ? chatHistory
      : chatHistory.filter((entry) => {
          const title = entry.title.toLocaleLowerCase();
          return historySearchTerms.every((term) => title.includes(term));
        });

  const handleReviewerHistorySelect = (
    navigationEntry: ChatHistoryNavigationEntry,
  ) => {
    const historyEntry = chatHistory.find(
      (entry) => entry.id === navigationEntry.id,
    );
    if (historyEntry) {
      window.history.pushState(
        null,
        "",
        `/thread/${encodeURIComponent(historyEntry.threadId)}`,
      );
      void loadConversation(historyEntry);
    }
  };

  const chatExperience = (
    <>
      <div
        className={cn(
          "grid min-h-0 flex-1 grid-cols-1 overflow-hidden p-0! md:grid-rows-1",
          isReviewerExperience
            ? "grid-rows-[minmax(0,1fr)] md:grid-cols-[300px_minmax(0,1fr)]"
            : isHistoryCollapsed
              ? "grid-rows-[auto_minmax(0,1fr)] lg:grid-cols-[3.5rem_minmax(0,1fr)]"
              : "grid-rows-[auto_minmax(0,1fr)] lg:grid-cols-[300px_minmax(0,1fr)]",
        )}
      >
        {isReviewerExperience ? (
          <ChatHistoryNavigation
            brand={<StudioLogo />}
            emptyLabel={translate("studio.evalNew.playHistory.empty")}
            entries={reviewerHistoryEntries}
            error={historyError}
            footer={
              <StudioUserFooter
                isAuthenticated={isAuthenticated}
                signIn={signIn}
                signOut={signOut}
                user={user}
              />
            }
            historyLabel={translate("studio.evalNew.smeChat.history")}
            isBusy={isSending || isLoadingHistory}
            isLoading={
              connectionStatus !== "disconnected" && !hasLoadedHistoryList
            }
            isMobileOpen={isMobileHistoryOpen}
            isNewChatDisabled={!canStartOrContinueChat}
            loadingLabel={translate("studio.evalNew.playHistory.loading")}
            newChatLabel={translate("studio.evalNew.playHistory.newChat")}
            onMobileClose={() => setIsMobileHistoryOpen(false)}
            onNewChat={startNewConversation}
            onSelect={handleReviewerHistorySelect}
            selectedId={threadId}
          />
        ) : isHistoryCollapsed ? (
          <aside
            className="hidden flex-col items-center gap-4 border-r p-2 lg:flex"
            aria-label="Chat history"
          >
            <TooltipIconButton
              tooltip={translate("studio.evalNew.playHistory.expand")}
              variant="outline"
              className="size-9 rounded-md"
              onClick={() => setIsHistoryCollapsed(false)}
            >
              <ArrowRight className="h-4 w-4" />
            </TooltipIconButton>
          </aside>
        ) : (
          <aside
            className="flex max-h-52 min-h-0 flex-col gap-5 border-b p-5 lg:max-h-none lg:border-r lg:border-b-0"
            aria-label="Chat history"
          >
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="outline"
                className="h-12 flex-1 justify-center gap-2"
                onClick={startNewConversation}
                disabled={isSending || isLoadingHistory}
              >
                <Plus className="h-4 w-4" />
                {translate("studio.evalNew.playHistory.newChat")}
              </Button>
              <TooltipIconButton
                tooltip={translate("studio.evalNew.playHistory.collapse")}
                variant="outline"
                className="hidden size-9 shrink-0 rounded-md lg:flex"
                onClick={() => setIsHistoryCollapsed(true)}
              >
                <ArrowLeft className="h-4 w-4" />
              </TooltipIconButton>
            </div>
            <SearchField
              autoCompleteType="off"
              isFullWidth
              label="Search chat history"
              onChange={(event) => setHistoryQuery(event.target.value)}
              onClear={() => setHistoryQuery("")}
              placeholder="Search keywords"
              value={historyQuery}
              variant="filled"
            />
            <div className="min-h-0 flex-1 overflow-y-auto">
              {isPlayHistoryLoading ? (
                <PlayHistorySkeleton />
              ) : historyError ? null : visiblePlayHistory.length === 0 ? (
                <p
                  className="text-muted-foreground px-2 py-8 text-center"
                  style={{ fontSize: TypographySizeBody }}
                >
                  {translate(
                    historySearchTerms.length > 0
                      ? "studio.evalNew.playHistory.noMatches"
                      : "studio.evalNew.playHistory.empty",
                  )}
                </p>
              ) : (
                visiblePlayHistory.map((historyEntry) => {
                  const updatedDate = format(
                    new Date(historyEntry.updatedAt),
                    "MM/dd/yyyy",
                  );
                  const updatedAtLabel = translate(
                    "studio.evalNew.smeChat.lastUpdated",
                    {
                      date: updatedDate,
                    },
                  );
                  const coworkerSkillCount = historyEntry.skillIds?.length;
                  const historySubtitle = coworkerSkillCount
                    ? translate("studio.evalNew.playHistory.subtitle", {
                        count: coworkerSkillCount,
                        agentWord: translate(
                          coworkerSkillCount === 1
                            ? "studio.evalNew.playHistory.agentWordSingular"
                            : "studio.evalNew.playHistory.agentWordPlural",
                        ),
                        date: updatedDate,
                      })
                    : updatedAtLabel;

                  return (
                    <button
                      key={historyEntry.id}
                      type="button"
                      onClick={() => {
                        window.history.pushState(
                          null,
                          "",
                          `/play/thread/${encodeURIComponent(historyEntry.threadId)}`,
                        );
                        void loadConversation(historyEntry);
                      }}
                      disabled={isSending || isLoadingHistory}
                      aria-current={
                        threadId === historyEntry.threadId ? "true" : undefined
                      }
                      className="hover:bg-muted/50 aria-current:bg-muted/70 flex w-full items-start gap-2 rounded px-2 py-3 text-left transition-colors disabled:cursor-wait"
                      style={{ fontFamily: "inherit" }}
                    >
                      <ChatIcon
                        aria-hidden="true"
                        sx={{ flexShrink: 0, marginTop: "0.125rem" }}
                      />
                      <span className="min-w-0 flex-1">
                        <p
                          className="truncate"
                          title={historyEntry.title}
                          style={{
                            fontFamily: TypographyFamilyBody,
                            fontSize: TypographySizeBody,
                            fontWeight: TypographyWeightHeading,
                            lineHeight: TypographyLineHeightBody,
                          }}
                        >
                          {historyEntry.title}
                        </p>
                        <span
                          className="mt-2 block"
                          style={{
                            color: HueNeutral700,
                            fontFamily: TypographyFamilyBody,
                            fontSize: TypographySizeSubordinate,
                            fontWeight: TypographyWeightBody,
                            lineHeight: TypographyLineHeightBody,
                          }}
                        >
                          {historySubtitle}
                        </span>
                      </span>
                    </button>
                  );
                })
              )}
            </div>
          </aside>
        )}
        <section
          className="flex min-w-0 flex-col overflow-hidden p-0!"
          aria-label="Coworker skill chat"
          style={{
            backgroundColor: isReviewerExperience
              ? HueNeutral50
              : HueNeutralWhite,
          }}
        >
          <div
            className={cn(
              "flex shrink-0 text-sm font-medium",
              isReviewerExperience
                ? hasThreadContext
                  ? "min-h-20 items-center px-5 py-4 md:min-h-[140px] md:items-start md:px-10 md:pt-14 md:pb-4 lg:px-16"
                  : "min-h-20 items-center px-5 py-4 md:min-h-0 md:px-10 md:py-0 lg:px-16"
                : hasThreadContext
                  ? "min-h-20 items-center px-5 py-3 md:min-h-[112px] md:items-start md:px-10 md:pt-8 md:pb-3 lg:px-16"
                  : "min-h-20 items-center px-5 py-4 md:px-10 lg:px-16",
            )}
          >
            <div
              className={cn(
                "mx-auto flex w-full max-w-[1038px] items-start justify-between gap-4",
                !isReviewerExperience &&
                  "flex-col 2xl:flex-row 2xl:items-center",
              )}
              data-testid="chat-header-content"
            >
              <div
                className={cn(
                  "flex min-w-0 flex-1 gap-3",
                  isReviewerExperience && hasThreadContext
                    ? "items-start md:items-center"
                    : "items-center",
                )}
              >
                {isReviewerExperience && (
                  <TooltipIconButton
                    tooltip={translate("studio.evalNew.smeChat.openHistory")}
                    variant="outline"
                    className="size-[44px] shrink-0 rounded-md md:hidden"
                    onClick={() => setIsMobileHistoryOpen(true)}
                  >
                    <Menu
                      aria-hidden="true"
                      style={{ height: "24px", width: "24px" }}
                    />
                  </TooltipIconButton>
                )}
                {isChatLoading ? (
                  <div
                    className="flex min-w-0 flex-1 flex-col gap-2"
                    data-testid="chat-header-loading"
                  >
                    <SkeletonShimmer
                      width="min(18rem, 62vw)"
                      height={24}
                    />
                    {hasThreadContext && (
                      <SkeletonShimmer
                        width="min(14rem, 48vw)"
                        height={14}
                      />
                    )}
                  </div>
                ) : (
                  (!isReviewerExperience || threadId) && (
                    <div className="min-w-0 flex-1">
                      {isGeneratingConversationTitle ? (
                        <div
                          data-testid="conversation-title-loading"
                          role="status"
                        >
                          <span className="sr-only">
                            {translate(
                              "studio.evalNew.playChatToolbar.generatingTitle",
                            )}
                          </span>
                          <SkeletonShimmer
                            width="min(18rem, 62vw)"
                            height={24}
                          />
                        </div>
                      ) : (
                        <h1
                          className={cn(
                            "w-full",
                            isReviewerExperience ? "truncate" : "break-words",
                          )}
                          style={{
                            color: TypographyColorHeading,
                            fontFamily: TypographyFamilyHeading,
                            fontSize: TypographySizeHeading5,
                            fontWeight: TypographyWeightHeading,
                            lineHeight: TypographyLineHeightHeading5,
                          }}
                          data-testid={
                            !isReviewerExperience && !threadId
                              ? "new-chat-title"
                              : undefined
                          }
                        >
                          {conversationTitle ??
                            translate(
                              "studio.evalNew.playChatToolbar.selectAgentPlaceholder",
                            )}
                        </h1>
                      )}
                      {(agentCountLabel || threadId) && (
                        <Box
                          sx={{
                            alignItems: "center",
                            color: TypographyColorSubordinate,
                            display: "flex",
                            fontFamily: TypographyFamilyBody,
                            fontSize: TypographySizeBody,
                            fontWeight: TypographyWeightBody,
                            gap: Spacing2,
                            flexWrap: "wrap",
                            minHeight: "21px",
                            lineHeight: TypographyLineHeightBody,
                            marginTop: Spacing1,
                            minWidth: 0,
                            maxWidth: "100%",
                            width: "fit-content",
                          }}
                        >
                          {!isReviewerExperience && agentCountLabel && (
                            <PlainTextTooltip
                              placement="bottom-start"
                              text={selectedSkillNames.join(", ")}
                            >
                              <span className="cursor-help text-[var(--ods-blue-600)]">
                                {agentCountLabel}
                              </span>
                            </PlainTextTooltip>
                          )}
                          {!isReviewerExperience && threadUpdatedAtLabel && (
                            <span>{threadUpdatedAtLabel}</span>
                          )}
                          {threadId && (
                            <>
                              {!isReviewerExperience &&
                                (agentCountLabel || threadUpdatedAtLabel) && (
                                  <span
                                    aria-hidden="true"
                                    className="text-[var(--ods-neutral-300)]"
                                  >
                                    |
                                  </span>
                                )}
                              <span className="min-w-0 break-all">
                                {translate("studio.evalNew.smeChat.threadId", {
                                  threadId,
                                })}
                              </span>
                              <Box
                                sx={{
                                  flexShrink: 0,
                                  "& button": {
                                    height: "21px",
                                    minHeight: "21px",
                                    minWidth: "21px",
                                    padding: 0,
                                    width: "21px",
                                  },
                                }}
                              >
                                <OdysseyButton
                                  ariaLabel={translate(
                                    "studio.evalNew.playChatToolbar.copyThreadId",
                                  )}
                                  label=""
                                  onClick={() => void handleCopyThreadId()}
                                  size="small"
                                  startIcon={
                                    <CopyIcon sx={{ fontSize: "18px" }} />
                                  }
                                  tooltipText={translate(
                                    "studio.evalNew.playChatToolbar.copyThreadId",
                                  )}
                                  variant="floating"
                                />
                              </Box>
                            </>
                          )}
                        </Box>
                      )}
                    </div>
                  )
                )}
              </div>
              <div
                className={cn(
                  "flex shrink-0 items-center gap-2",
                  !isReviewerExperience &&
                    "w-full justify-between 2xl:w-auto 2xl:justify-end",
                )}
              >
                {!isReviewerExperience &&
                  (selectedSkillNames.length > 0 || threadId) && (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => setIsSelectAgentsOpen(true)}
                    >
                      {translate(
                        "studio.evalNew.playSelectAgentsDrawer.changeAgents",
                      )}
                    </Button>
                  )}
                {!connection && (
                  <ConnectOktaResources
                    ref={connectOktaResourcesRef}
                    hideConnectedStatus={isReviewerExperience}
                    onStatusChange={setLocalConnectionStatus}
                  />
                )}
              </div>
            </div>
          </div>
          <div
            className={cn(
              "min-h-0 flex-1 overflow-y-auto px-5 md:px-10 lg:px-16",
              isReviewerExperience || threadId ? "py-2" : "py-4",
            )}
            data-testid="chat-scroll-region"
          >
            <div
              className="mx-auto flex min-h-full w-full max-w-[1038px] flex-col"
              data-testid="conversation-content"
            >
              {playLoadError && (
                <Box sx={{ marginBlockEnd: Spacing3 }}>
                  <Banner
                    role="alert"
                    severity="error"
                    text={playLoadError}
                    testId="play-chat-load-error"
                  />
                </Box>
              )}
              {conversationLoadError ? null : isChatLoading ? (
                <ReviewerConversationSkeleton label="Loading chat" />
              ) : isLoadingHistory ? (
                <ReviewerConversationSkeleton />
              ) : messages.length > 0 ? (
                <Conversation
                  thread={{
                    id: threadId ?? "",
                    title: "Chat with coworker skills",
                    messages,
                  }}
                  isThinking={isSending}
                  thinkingLabel={thinkingLabel}
                  onHitlDecision={handleHitlDecision}
                  onHitlFormSubmit={handleHitlFormSubmit}
                  showRoutedSkill
                  negativeFeedbackReasons={NEGATIVE_FEEDBACK_REASONS}
                  misroutedFeedbackReason={MISROUTED_REASON}
                  feedbackAgentOptions={feedbackAgentOptions}
                  feedbackAgentPickerLabel={translate(
                    "studio.evalNew.playFeedback.misroutedAgentLabel",
                  )}
                  feedbackDisclaimer={
                    <>
                      {translate(
                        "studio.evalNew.playFeedback.disclaimerPrefix",
                      )}
                      <a
                        href="https://www.okta.com/legal/personnel-policy/"
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {translate("studio.evalNew.playFeedback.privacyNotice")}
                      </a>
                      {translate(
                        "studio.evalNew.playFeedback.disclaimerSuffix",
                      )}
                    </>
                  }
                  onFeedbackSubmit={async (
                    feedbackThreadId,
                    messageId,
                    question,
                    answer,
                    payload,
                  ) => {
                    const message = messages.find(
                      (candidate) => candidate.id === messageId,
                    );
                    const routedSkillId = skills.find(
                      (skill) =>
                        skill.skill_name ===
                        (message?.routed_skills?.[0] ?? message?.routed_skill),
                    )?.skill_id;
                    const reason = payload.reasons?.[0];
                    const category = reason
                      ? FEEDBACK_REASON_TO_CATEGORY[reason]
                      : undefined;

                    try {
                      await apiClient.eval.submitFeedback({
                        thread_id: feedbackThreadId,
                        message_id: messageId,
                        helpful: payload.helpful,
                        category: payload.helpful ? undefined : category,
                        detail: payload.text,
                        routed_skill_id: routedSkillId,
                        correct_skill_id: payload.correctAgentId,
                        question,
                        answer,
                        source_docs: message?.source_list,
                      });
                    } catch (error) {
                      // Studio's eval api checks the thread with the okta-one
                      // cookie, so a 428/401 here means the session is gone:
                      // show Connect again, as a failed chat send does.
                      if (
                        error instanceof StudioApiError &&
                        (error.status === 428 || error.status === 401)
                      ) {
                        connectOktaResourcesRef.current?.markDisconnected();
                      }
                      throw error;
                    }
                  }}
                />
              ) : !canChat ? (
                <div
                  className="text-muted-foreground flex h-full min-h-80 items-center justify-center text-center text-sm"
                  role="status"
                >
                  Chat is restricted in this environment. Contact a Studio Super
                  Admin for access.
                </div>
              ) : isReviewerExperience && skillsQuery.isLoading ? (
                <div
                  className="text-muted-foreground flex h-full min-h-80 items-center justify-center text-center text-sm"
                  role="status"
                >
                  {translate("studio.evalNew.smeChat.loadingSkills")}
                </div>
              ) : isReviewerExperience &&
                connectionStatus === "connected" &&
                !reviewerHasTestableSkills ? (
                <div className="flex h-full min-h-80 flex-col items-center justify-center gap-2 p-6 text-center">
                  <p className="text-foreground text-lg font-medium">
                    {translate("studio.evalNew.smeChat.noSkillsTitle")}
                  </p>
                  <p className="text-muted-foreground max-w-xl text-sm leading-6">
                    {translate("studio.evalNew.smeChat.noSkillsDescription")}
                  </p>
                </div>
              ) : isReviewerExperience &&
                !routedThreadId &&
                connectionStatus !== "disconnected" ? (
                <div
                  className="flex min-h-80 w-full flex-1 flex-col items-center justify-center gap-2 p-6 text-center"
                  data-testid="sme-chat-empty-state"
                >
                  <p className="text-foreground w-full text-center text-lg font-medium">
                    {translate("studio.evalNew.smeChat.emptyTitle")}
                  </p>
                  <p className="text-muted-foreground w-full max-w-xl text-center text-sm leading-6">
                    {translate("studio.evalNew.smeChat.emptyDescription")}
                  </p>
                </div>
              ) : !routedThreadId && connectionStatus !== "disconnected" ? (
                <div className="flex min-h-80 w-full flex-1 flex-col items-center justify-center gap-4 p-6 text-center">
                  <div className="flex flex-col items-center gap-2 text-center">
                    {selectedSkillIds.size === 0 && (
                      <p className="text-foreground w-full text-[22px] leading-[27.5px] font-medium">
                        {translate("studio.evalNew.playEmptyState.title")}
                      </p>
                    )}
                    <p className="text-muted-foreground w-full text-sm leading-[21px]">
                      {translate("studio.evalNew.playEmptyState.description")}
                    </p>
                  </div>
                  {selectedSkillIds.size === 0 && (
                    <Button
                      type="button"
                      onClick={() => setIsSelectAgentsOpen(true)}
                    >
                      {translate(
                        "studio.evalNew.playEmptyState.selectAgentsButton",
                      )}
                    </Button>
                  )}
                </div>
              ) : connectionStatus === "disconnected" ? (
                <div
                  className="text-muted-foreground flex min-h-80 w-full flex-1 flex-col items-center justify-center gap-2 text-center"
                  data-testid="disconnected-chat-empty-state"
                >
                  <Bot className="h-8 w-8" />
                  <p style={{ fontSize: TypographySizeBody }}>
                    Connect Okta One resources to start chatting.
                  </p>
                </div>
              ) : null}
            </div>
          </div>
          {(isReviewerExperience || selectedSkillIds.size > 0) && (
            <form
              className={cn(
                "flex shrink-0 gap-3 px-5 pt-3 md:px-10 lg:px-16",
                isReviewerExperience ? "pb-6 md:pb-10" : "pb-5 md:pb-8",
              )}
              aria-label="Send a chat message"
              onSubmit={(event) => {
                event.preventDefault();
                void sendMessage();
              }}
            >
              <div
                className="mx-auto flex w-full max-w-[1038px] items-stretch gap-3"
                data-testid="composer-content"
              >
                <Input
                  aria-label="Message input"
                  className={cn(
                    "min-w-0 flex-1 shadow-none",
                    "focus-visible:ring-0 focus-visible:ring-offset-0",
                  )}
                  style={{
                    background: HueNeutralWhite,
                    borderColor: BorderColorControl,
                    borderRadius: BorderRadiusMain,
                    color: TypographyColorBody,
                    fontFamily: TypographyFamilyBody,
                    fontSize: TypographySizeBody,
                    fontWeight: TypographyWeightBody,
                    height: "40px",
                    lineHeight: "120%",
                    minHeight: "40px",
                    padding: `${Spacing1} ${Spacing3}`,
                    boxShadow: isComposerFocused
                      ? "0 0 12px rgba(117, 73, 243, 0.4)"
                      : "none",
                  }}
                  placeholder={
                    isReviewerExperience
                      ? threadId
                        ? translate(
                            "studio.evalNew.smeChat.followUpPlaceholder",
                          )
                        : translate("studio.evalNew.smeChat.inputPlaceholder")
                      : threadId
                        ? "Ask a follow-up question..."
                        : "Ask your coworker skills a question"
                  }
                  value={message}
                  onChange={(event) => setMessage(event.target.value)}
                  onBlur={() => setIsComposerFocused(false)}
                  onFocus={() => setIsComposerFocused(true)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      event.currentTarget.form?.requestSubmit();
                    }
                  }}
                  disabled={
                    !canChat ||
                    !canStartOrContinueChat ||
                    connectionStatus !== "connected" ||
                    selectedSkillIds.size === 0 ||
                    isSending ||
                    Boolean(conversationLoadError) ||
                    isLoadingHistory
                  }
                />
                {isReviewerExperience ? (
                  <Box
                    sx={{
                      flexShrink: 0,
                      "& button": {
                        borderColor: HueNeutral300,
                        borderRadius: BorderRadiusMain,
                        boxSizing: "border-box",
                        gap: Spacing1,
                        height: "40px",
                        maxWidth: "90px",
                        minHeight: "40px",
                        minWidth: "90px",
                        padding: `${Spacing3} ${Spacing4}`,
                        width: "90px",
                      },
                    }}
                  >
                    <OdysseyButton
                      ariaLabel="Send message"
                      isDisabled={!canSend}
                      label="Send"
                      size="large"
                      startIcon={
                        <Send
                          aria-hidden="true"
                          size={16}
                        />
                      }
                      type="submit"
                      variant="secondary"
                    />
                  </Box>
                ) : (
                  <Button
                    type="submit"
                    disabled={!canSend}
                    aria-label="Send message"
                    variant="outline"
                    className="h-[40px] w-[90px] shrink-0 gap-1"
                  >
                    <Send className="h-4 w-4" />
                    <span className="hidden sm:inline">Send</span>
                  </Button>
                )}
              </div>
            </form>
          )}
        </section>
      </div>
      {!isReviewerExperience && (
        <SelectAgentsDrawer
          isOpen={isSelectAgentsOpen}
          onClose={() => setIsSelectAgentsOpen(false)}
          selectedSkillIds={selectedSkillIds}
          onApply={applySelectedSkills}
        />
      )}
      {successToast ? (
        <ToastStack>
          <Toast
            autoHideDuration={SUCCESS_TOAST_AUTO_DISMISS_MS}
            isVisible
            onHide={() => setSuccessToast(null)}
            role="status"
            severity="success"
            text={successToast}
          />
        </ToastStack>
      ) : null}
    </>
  );

  if (isReviewerExperience) {
    return (
      <Box
        component="div"
        id="studio-reviewer-chat"
        sx={{
          backgroundColor: HueNeutral50,
          display: "flex",
          flexDirection: "column",
          height: "100dvh",
          minHeight: 0,
          minWidth: 0,
          overflow: "hidden",
          position: "relative",
        }}
      >
        {chatExperience}
      </Box>
    );
  }

  return (
    <ListingDataViewFrame
      sx={{
        backgroundColor: HueNeutralWhite,
        border: 0,
        borderRadius: BorderRadiusOuter,
        boxShadow: "none",
        display: "flex",
        flexDirection: "column",
        height: "100%",
        minHeight: "24rem",
        "& > div > * + *": {
          borderBlockStart: 0,
        },
      }}
    >
      {chatExperience}
    </ListingDataViewFrame>
  );
}

export function PlayWithAgents(props: PlayWithAgentsProps) {
  const params = useSearchParams();
  return (
    <PlayWithAgentsContent
      {...props}
      initialSkillId={params.get("skillId") || undefined}
    />
  );
}

export function ReviewerChatContent() {
  return <PlayWithAgentsContent experience="reviewer" />;
}
