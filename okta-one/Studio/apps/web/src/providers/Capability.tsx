"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useAuthContext } from "@/providers/Auth";
import { apiClient } from "@/lib/apiClient";
import {
  AssumedRole,
  CapabilityState,
  PolicyKey,
  RbacAccessResponse,
  StudioEntityType,
  canUsePolicy as canUsePolicyForAccess,
  hasOwnership as hasOwnershipForAccess,
  hasStudioRole as hasStudioRoleForAccess,
  isSuperAdmin as isSuperAdminForAccess,
  isReviewerOnly as isReviewerOnlyForAccess,
  owns as ownsInAccess,
  parseRbacAccess,
} from "@/lib/capabilities";

const CapabilityContext = createContext<CapabilityState | undefined>(undefined);
const STUDIO_VIEW_STORAGE_PREFIX = "studio.activeView";

function studioViewStorageKey(email: string): string {
  return `${STUDIO_VIEW_STORAGE_PREFIX}:${email.trim().toLowerCase()}`;
}

function readStoredStudioView(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStoredStudioView(key: string, view: "builder" | "reviewer") {
  try {
    window.localStorage.setItem(key, view);
  } catch {
    // The preference is optional; the active in-memory view still changes.
  }
}

function removeStoredStudioView(key: string) {
  try {
    window.localStorage.removeItem(key);
  } catch {
    // Storage may be blocked by browser privacy settings.
  }
}

function applyStoredStudioView(access: RbacAccessResponse): RbacAccessResponse {
  if (typeof window === "undefined") {
    return access;
  }
  const storageKey = studioViewStorageKey(access.email);
  if (!access.canSwitchReviewerView) {
    removeStoredStudioView(storageKey);
    return access;
  }
  const storedView = readStoredStudioView(storageKey);
  if (storedView !== "builder" && storedView !== "reviewer") return access;
  return { ...access, activeView: storedView };
}

export function CapabilityProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const { isAuthenticated, user } = useAuthContext();
  const queryClient = useQueryClient();
  const [access, setAccess] = useState<RbacAccessResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);
  const abortController = useRef<AbortController | null>(null);

  const refresh = useCallback(
    async (options?: { throwOnError?: boolean }) => {
      if (!isAuthenticated) {
        requestId.current += 1;
        abortController.current?.abort();
        abortController.current = null;
        setAccess(null);
        setError(null);
        setIsLoading(false);
        if (options?.throwOnError) throw new Error("Authentication required");
        return;
      }

      const currentRequestId = ++requestId.current;
      abortController.current?.abort();
      const currentAbortController = new AbortController();
      abortController.current = currentAbortController;
      setIsLoading(true);
      setError(null);

      try {
        const response = await fetch("/api/rbac/access", {
          method: "GET",
          headers: { Accept: "application/json" },
          cache: "no-store",
          signal: currentAbortController.signal,
        });
        const payload = await response.json().catch(() => null);

        if (!response.ok) {
          const message =
            payload && typeof payload === "object" && "error" in payload
              ? String((payload as { error: unknown }).error)
              : `RBAC access request failed (${response.status})`;
          throw new Error(message);
        }

        const parsedAccess = applyStoredStudioView(parseRbacAccess(payload));
        if (currentRequestId === requestId.current) {
          setAccess(parsedAccess);
        } else if (options?.throwOnError) {
          throw new Error("Permission refresh superseded");
        }
      } catch (caughtError) {
        if (currentRequestId !== requestId.current) {
          if (options?.throwOnError) throw caughtError;
          return;
        }
        if (
          caughtError instanceof DOMException &&
          caughtError.name === "AbortError"
        ) {
          if (options?.throwOnError) throw caughtError;
          return;
        }
        const message =
          caughtError instanceof Error
            ? caughtError.message
            : "Failed to load RBAC access";
        setAccess(null);
        setError(message);
        if (options?.throwOnError) throw caughtError;
      } finally {
        if (currentRequestId === requestId.current) {
          setIsLoading(false);
        }
      }
    },
    [isAuthenticated],
  );

  useEffect(() => {
    void refresh();
    return () => {
      requestId.current += 1;
      abortController.current?.abort();
      abortController.current = null;
    };
  }, [refresh, user?.email]);

  const assumeRole = useCallback(
    async (role: AssumedRole) => {
      if (access) {
        writeStoredStudioView(studioViewStorageKey(access.email), "builder");
      }
      await apiClient.rbac.assumeRole({ role });
      queryClient.clear();
      await refresh({ throwOnError: true });
    },
    [access, queryClient, refresh],
  );

  const revertRole = useCallback(async () => {
    await apiClient.rbac.revertRole();
    queryClient.clear();
    await refresh({ throwOnError: true });
  }, [queryClient, refresh]);

  const changeStudioView = useCallback(
    async (activeView: "builder" | "reviewer") => {
      if (!access?.canSwitchReviewerView) {
        throw new Error("Both Builder and Reviewer access are required");
      }
      writeStoredStudioView(studioViewStorageKey(access.email), activeView);
      setAccess((current) => (current ? { ...current, activeView } : current));
    },
    [access],
  );

  const switchToReviewerView = useCallback(
    () => changeStudioView("reviewer"),
    [changeStudioView],
  );
  const switchToBuilderView = useCallback(
    () => changeStudioView("builder"),
    [changeStudioView],
  );

  const value = useMemo<CapabilityState>(
    () => ({
      access,
      isLoading,
      error,
      refresh,
      assumeRole,
      revertRole,
      switchToReviewerView,
      switchToBuilderView,
      isSuperAdmin: isSuperAdminForAccess(access),
      isReviewerOnly: isReviewerOnlyForAccess(access),
      owns: (entityType: StudioEntityType, entityId: string) =>
        ownsInAccess(access, entityType, entityId),
      hasOwnership: (entityType: StudioEntityType) =>
        hasOwnershipForAccess(access, entityType),
      canUsePolicy: (policyKey: PolicyKey) =>
        canUsePolicyForAccess(access, policyKey),
      hasStudioRole: hasStudioRoleForAccess(access),
    }),
    [
      access,
      assumeRole,
      error,
      isLoading,
      refresh,
      revertRole,
      switchToBuilderView,
      switchToReviewerView,
    ],
  );

  return (
    <CapabilityContext.Provider value={value}>
      {children}
    </CapabilityContext.Provider>
  );
}

export function useCapabilityContext(): CapabilityState {
  const context = useContext(CapabilityContext);
  if (!context) {
    throw new Error(
      "useCapabilityContext must be used within a CapabilityProvider",
    );
  }
  return context;
}
