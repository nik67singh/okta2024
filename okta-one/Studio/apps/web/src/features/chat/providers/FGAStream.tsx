/**
 * FGA Stream Provider - Complete Working Version
 * Handles thread creation with metadata and sidebar refresh
 */

"use client";

import React, {
  ReactNode,
  useState,
  useEffect,
  useRef,
  useMemo,
  useCallback,
  createContext,
  useContext,
} from "react";
import { useSession } from "next-auth/react";
import { useStream } from "@langchain/langgraph-sdk/react";
import { type Message } from "@langchain/langgraph-sdk";
import {
  uiMessageReducer,
  type UIMessage,
  type RemoveUIMessage,
} from "@langchain/langgraph-sdk/react-ui";
import { useQueryState } from "nuqs";
import { getDeployments } from "@/lib/environment/deployments";
import { createClient, createLegacyClient } from "@/lib/client";
import { useAuthContext } from "@/providers/Auth";
import {
  createLangGraphMetadata,
  extractThreadTitle,
} from "@/lib/langgraph-constants";
import { useThreadUpdate } from "@/contexts/ThreadUpdateContext";
import { ChatModeLanding } from "@/features/chat/components/chat-mode-landing";
import { SkillSelectionScreen } from "@/features/chat/components/chat-mode-landing/skill-selection-screen";
import { MockChatProvider } from "./MockChatProvider";

export type StateType = { messages: Message[]; ui?: UIMessage[] };

// Stable empty array to avoid re-renders in dependency arrays
const EMPTY_SOURCES: any[] = [];

const useTypedStream = useStream<
  StateType,
  {
    UpdateType: {
      messages?: Message[] | Message | string;
      ui?: (UIMessage | RemoveUIMessage)[] | UIMessage | RemoveUIMessage;
    };
    CustomEventType: UIMessage | RemoveUIMessage;
  }
>;

type StreamContextType = ReturnType<typeof useTypedStream>;
const StreamContext = createContext<StreamContextType | undefined>(undefined);

const LANGGRAPH_PROXY_URL =
  typeof window !== "undefined"
    ? `${window.location.origin}/api/fastapi/langgraph`
    : "/api/fastapi/langgraph";

const FGAStreamSession = ({
  children,
  sourceId,
  agentId,
  deploymentId,
  accessToken,
  userId,
  legacyDeploymentUrl,
}: {
  children: ReactNode;
  sourceId: string;
  agentId?: string;
  deploymentId: string;
  accessToken?: string;
  userId?: string;
  legacyDeploymentUrl?: string;
}) => {
  const deployment = legacyDeploymentUrl
    ? null
    : getDeployments().find((d) => d.id === deploymentId);
  const getSourceNameById = (id: string | null) => id || "Unknown Source";

  const effectiveDeploymentId = legacyDeploymentUrl
    ? "legacy-agent"
    : deploymentId;
  const graphId = deployment?.defaultGraphId || "react_agent";

  const memoizedClient = useMemo(() => {
    if (legacyDeploymentUrl) {
      return createLegacyClient(legacyDeploymentUrl, undefined, accessToken);
    }
    return createClient(effectiveDeploymentId, accessToken || "");
  }, [effectiveDeploymentId, accessToken, legacyDeploymentUrl]);

  const [threadId, setThreadId] = useQueryState("threadId");

  // Store pending submissions until threadId is available
  const pendingSubmitRef = useRef<{
    input: any;
    options: any;
  } | null>(null);

  // Get thread update context for triggering sidebar refresh
  const { triggerThreadRefresh } = useThreadUpdate();

  console.log("🚀 FGAStreamSession initializing with:", {
    proxyUrl: LANGGRAPH_PROXY_URL,
    deploymentId: effectiveDeploymentId,
    threadId: threadId || "new",
    sourceId,
    hasUserId: !!userId,
  });

  // Event callbacks
  const onCustomEventCallback = useCallback((event: any, options: any) => {
    console.log("📨 Stream custom event received:", event);
    options.mutate((prev: any) => {
      const ui = uiMessageReducer(prev.ui ?? [], event);
      return { ...prev, ui };
    });
  }, []);

  const onThreadIdCallback = useCallback(
    (id: string) => {
      console.log("🆔 Thread ID received:", id);
      if (id !== threadId) {
        console.log(
          "🔄 Updating threadId in query state from:",
          threadId,
          "to:",
          id,
        );
        setThreadId(id);
      }
    },
    [threadId, setThreadId],
  );

  const onErrorCallback = useCallback((error: any) => {
    console.error("❌ Stream error:", error);
  }, []);

  // ✅ CRITICAL: Trigger sidebar refresh when run completes
  const onFinishCallback = useCallback(() => {
    console.log("✅ Run finished, triggering sidebar refresh");
    // Trigger refresh so sidebar shows the new thread with complete conversation
    triggerThreadRefresh();
  }, [triggerThreadRefresh]);

  // Initialize useStream hook — routes through FastAPI proxy
  const streamValue = useTypedStream({
    apiUrl: LANGGRAPH_PROXY_URL,
    assistantId: graphId,
    threadId: threadId ?? null,

    onCustomEvent: onCustomEventCallback,
    onThreadId: onThreadIdCallback,
    onError: onErrorCallback,
    onFinish: onFinishCallback,

    reconnectOnMount: true,

    defaultHeaders: {
      "x-deployment-id": effectiveDeploymentId,
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
  });

  // ✅ Submit pending message when threadId becomes available
  useEffect(() => {
    if (threadId && pendingSubmitRef.current) {
      console.log("✅ ThreadId now available, submitting pending message");

      const { input, options } = pendingSubmitRef.current;

      // Submit with the updated hook state
      streamValue.submit(input, options);

      // Clear pending submission
      pendingSubmitRef.current = null;
    }
  }, [threadId, streamValue]);

  const effectiveSourceName = agentId ? sourceId : getSourceNameById(sourceId);

  // Function to create thread with metadata
  const createThreadWithMetadata = useCallback(
    async (threadTitle?: string) => {
      if (!userId || !sourceId) {
        console.warn(
          "❌ Cannot create thread: userId and sourceId are required",
        );
        throw new Error("userId and sourceId required for thread creation");
      }

      try {
        console.log("🔄 Creating thread with metadata");

        const metadata = createLangGraphMetadata(userId, sourceId, {
          ...(threadTitle &&
            threadTitle !== "New conversation" && { title: threadTitle }),
        });

        const thread = await memoizedClient.threads.create({
          metadata,
          graphId,
        });

        console.log("✅ Thread created with metadata:", thread.thread_id);
        return thread.thread_id;
      } catch (error) {
        console.error("❌ Failed to create thread with metadata:", error);
        throw new Error(`Thread creation failed: ${error}`);
      }
    },
    [userId, sourceId, memoizedClient],
  );

  // Enhanced stream value with proper submit logic
  const enhancedStreamValue = useMemo(
    () => ({
      ...streamValue,
      submit: async (input: any, options?: any) => {
        console.log("🚀 FGAStream submit called with:", {
          input:
            typeof input === "string" ? input.substring(0, 100) + "..." : input,
          hasOptions: !!options,
          sourceId,
          userId,
          effectiveSourceName,
          currentThreadId: threadId,
        });

        // Validation
        if (!effectiveSourceName) {
          throw new Error(`Source name not found for source ID: ${sourceId}`);
        }

        if (!userId) {
          throw new Error("User ID is required for message submission");
        }

        const threadTitle = extractThreadTitle(input);

        // Prepare enhanced options. The access token is NOT duplicated into
        // configurable/metadata here (BTGAI-3847): streamValue's own
        // defaultHeaders already carry it as a real Authorization header
        // (see useTypedStream above), which is how the agent's auth handler
        // reads it (backend/agent/auth.py). A configurable/metadata key
        // without a "__" prefix gets copied into LangSmith trace/run
        // metadata, so repeating the token there would leak it to anyone who
        // can read stored run data or traces.
        const enhancedOptions = {
          ...options,
          config: {
            ...options?.config,
            configurable: {
              ...options?.config?.configurable,
              agent_id: sourceId,
            },
          },
          graphId,
          metadata: createLangGraphMetadata(userId, sourceId, {
            ...options?.metadata,
            ...(threadTitle &&
              threadTitle !== "New conversation" && { title: threadTitle }),
          }),
        };

        console.log("📤 FGAStream enhanced options:", {
          hasConfig: !!enhancedOptions.config,
        });

        // ✅ Handle new thread creation
        if (!threadId) {
          console.log(
            "📝 No existing thread, creating new thread with metadata",
          );

          try {
            const newThreadId = await createThreadWithMetadata(threadTitle);

            // Update URL state
            setThreadId(newThreadId);

            // Store input and options for deferred submission
            pendingSubmitRef.current = {
              input,
              options: enhancedOptions,
            };

            console.log(
              "⏳ Thread created, waiting for hook to update with threadId...",
            );
            // The useEffect will handle the actual submission
            // onFinish callback will trigger sidebar refresh after run completes
            return;
          } catch (error) {
            console.error("❌ Thread creation failed:", error);
            throw error;
          }
        }

        // ✅ Existing thread: Submit immediately
        try {
          console.log("⏳ Submitting to existing thread:", threadId);
          streamValue.submit(input, enhancedOptions);
          console.log("✅ FGAStream submit completed successfully");
        } catch (error) {
          console.error("❌ FGAStream submit error:", error);
          throw error;
        }
      },
    }),
    [
      streamValue,
      threadId,
      effectiveSourceName,
      userId,
      sourceId,
      createThreadWithMetadata,
      setThreadId,
    ],
  );

  return (
    <StreamContext.Provider value={enhancedStreamValue}>
      {children}
    </StreamContext.Provider>
  );
};

export const FGAStreamProvider: React.FC<{ children: ReactNode }> = ({
  children,
}) => {
  const [sourceId, setSourceId] = useQueryState("sourceId");
  const [agentId] = useQueryState("agentId");
  const [deploymentId, setDeploymentId] = useQueryState("deploymentId");
  const [mode, setMode] = useQueryState("mode");
  const [legacyUrl] = useQueryState("legacyUrl");
  const [legacyAgentId] = useQueryState("legacyAgentId");
  const [skillId, setSkillId] = useQueryState("skillId");
  const [_skillName, setSkillName] = useQueryState("skillName");

  const effectiveSources = EMPTY_SOURCES;
  const effectiveLoading = false;
  const fgaCheckLoading = false;

  const [value, setValue] = useState("");
  const { session } = useAuthContext();
  const { data: nextAuthSession } = useSession();

  const userId = nextAuthSession?.user?.id || undefined;

  useEffect(() => {
    if (!deploymentId) {
      const deployments = getDeployments();
      const defaultDeployment = deployments.find((d) => d.isDefault);
      if (defaultDeployment) {
        setDeploymentId(defaultDeployment.id);
      }
    }
  }, [deploymentId, setDeploymentId]);

  // Ensure sourceId is set in the URL for okta-one mode so downstream
  // hooks (useThreadState / useThreadActions) can read it from query state
  useEffect(() => {
    if (mode === "okta-one" && !sourceId) {
      setSourceId("okta-one");
    }
  }, [mode, sourceId, setSourceId]);

  useEffect(() => {
    if (agentId) {
      return;
    }

    if (sourceId && !value) {
      setValue(sourceId);
      return;
    }

    if (!value && effectiveSources.length > 0) {
      const firstSource = effectiveSources[0];
      setValue(firstSource.id);
      setSourceId(firstSource.id);
    }
  }, [value, effectiveSources, setSourceId, agentId, sourceId]);

  useEffect(() => {
    if (!effectiveLoading && (agentId || sourceId)) {
      const timeoutId = setTimeout(() => {
        if (typeof window !== "undefined") {
          sessionStorage.removeItem("cameFromAgentsTab");
        }
      }, 1000);

      return () => clearTimeout(timeoutId);
    }
  }, [effectiveLoading, agentId, sourceId]);

  if (effectiveLoading) {
    return (
      <div className="flex w-full items-center justify-center p-4">
        <div className="bg-background flex min-h-64 max-w-3xl flex-col items-center justify-center rounded-lg border shadow-lg">
          <div className="flex flex-col items-center gap-4 p-6">
            <div className="h-9 w-9 animate-spin rounded-full border-[3px] border-[var(--ods-neutral-200)] border-t-[var(--ods-blue-500)]" />
            <div className="flex flex-col items-center gap-1">
              <h1 className="text-xl font-semibold tracking-tight text-[var(--ods-neutral-900)]">
                {fgaCheckLoading
                  ? "Checking permissions..."
                  : "Loading sources..."}
              </h1>
              <p className="text-sm text-[var(--ods-neutral-600)]">
                {fgaCheckLoading
                  ? "Determining if authorization is required for this agent."
                  : "Please wait while we load your available sources."}
              </p>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Mock modes: single-skill and skill-group need a skill selected first
  if (mode === "single-skill" || mode === "skill-group") {
    if (!skillId) {
      return (
        <SkillSelectionScreen
          mode={mode as "single-skill" | "skill-group"}
          onSelect={(id, name) => {
            setSkillId(id);
            setSkillName(name);
          }}
          onBack={() => {
            setMode(null);
          }}
        />
      );
    }
    return <MockChatProvider>{children}</MockChatProvider>;
  }

  // Legacy agent mode: use the "legacy-agent" deployment or user-provided URL
  if (mode === "legacy-agent") {
    const legacyDeployment = getDeployments().find(
      (d) => d.id === "legacy-agent",
    );
    const effectiveLegacyUrl = legacyUrl || legacyDeployment?.deploymentUrl;
    const effectiveLegacyAgentId = legacyAgentId || "react_agent";

    if (effectiveLegacyUrl) {
      return (
        <FGAStreamSession
          sourceId={effectiveLegacyAgentId}
          agentId={effectiveLegacyAgentId}
          deploymentId={legacyDeployment ? "legacy-agent" : "legacy-custom"}
          accessToken={session?.accessToken}
          userId={userId}
          legacyDeploymentUrl={
            legacyDeployment ? undefined : effectiveLegacyUrl
          }
        >
          {children}
        </FGAStreamSession>
      );
    }
  }

  // Existing flow: agent selected via URL params (from Agents page or direct link)
  if (agentId && sourceId && deploymentId) {
    return (
      <FGAStreamSession
        sourceId={sourceId}
        agentId={agentId ?? undefined}
        deploymentId={deploymentId}
        accessToken={session?.accessToken}
        userId={userId}
      >
        {children}
      </FGAStreamSession>
    );
  }

  // Okta One mode: use "okta-one" deployment
  if (mode === "okta-one") {
    const oktaDeployment =
      getDeployments().find((d) => d.id === "okta-one") ||
      getDeployments().find((d) => d.isDefault);
    const oktaDeploymentId = oktaDeployment?.id || deploymentId || "okta-one";
    return (
      <FGAStreamSession
        sourceId={sourceId || "okta-one"}
        deploymentId={oktaDeploymentId}
        accessToken={session?.accessToken}
        userId={userId}
      >
        {children}
      </FGAStreamSession>
    );
  }

  // No mode selected — show landing page
  return <ChatModeLanding />;
};

export const useStreamContext = (): StreamContextType => {
  const context = useContext(StreamContext);
  if (context === undefined) {
    throw new Error("useStreamContext must be used within a FGAStreamProvider");
  }
  return context;
};

export default StreamContext;
