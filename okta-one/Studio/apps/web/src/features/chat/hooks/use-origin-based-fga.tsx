import { useState, useEffect, useCallback } from "react";
import { useAuthContext } from "@/providers/Auth";
import { useFGASources } from "@/features/chat/hooks";

interface FGACheckResult {
  requiresFGA: boolean;
  sourceId: string;
  appId?: string;
  platform?: string;
  fgaCheck?: boolean;
  reason?: string;
}

/**
 * Hook to intelligently check if FGA is required based on navigation origin
 * - If coming from All Agents tab: Skip FGA (already filtered)
 * - If direct URL access: Check FGA permissions
 * - If direct agentId: Skip FGA (Slack manager agents)
 */
export function useOriginBasedFGA(
  sourceId: string | null,
  agentId: string | null,
) {
  const { session } = useAuthContext();
  const [fgaCheckResult, setFgaCheckResult] = useState<FGACheckResult | null>(
    null,
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Only call FGA sources if we determine FGA is needed
  const [shouldCallFGA, setShouldCallFGA] = useState(false);
  const fgaSourcesResult = useFGASources();

  // Skip FGA entirely if we have a direct agentId (Slack manager agents)
  const skipFGACheck = Boolean(agentId);

  /**
   * Detect if user came from All Agents tab or direct URL access
   */
  const detectNavigationOrigin = useCallback(() => {
    // Check if there's a referrer indicating navigation from All Agents tab
    const referrer = document.referrer;
    const isFromAgentsTab =
      referrer.includes("/") &&
      (referrer.includes("agents") ||
        referrer.includes("dashboard") ||
        sessionStorage.getItem("cameFromAgentsTab") === "true");

    // Check URL parameters that might indicate direct access
    const urlParams = new URLSearchParams(window.location.search);
    const hasDirectParams =
      urlParams.has("agentId") || urlParams.has("sourceId");

    return {
      isFromAgentsTab,
      isDirectAccess: !isFromAgentsTab && hasDirectParams,
    };
  }, []);

  /**
   * Check if a specific agent requires FGA permissions (for direct access)
   */
  const checkFGARequirement = useCallback(async (sourceId: string) => {
    try {
      setLoading(true);
      setError(null);

      const result: FGACheckResult = await response.json();

      // Only enable FGA sources hook if FGA is required
      if (result.requiresFGA) {
        /* FGA required - no action needed here */
      } else {
        /* ignored */
      }

      return result;
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : "Failed to check FGA requirement";
      console.error("❌ Error checking FGA requirement:", err);
      setError(errorMessage);

      // Fail safe - if we can't check, assume FGA is required
      setShouldCallFGA(true);
      return {
        requiresFGA: true,
        sourceId,
        reason: "Error checking FGA requirement",
      };
    } finally {
      setLoading(false);
    }
  }, []);

  // Main logic for determining FGA requirement
  useEffect(() => {
    if (skipFGACheck) {
      setShouldCallFGA(false);
      return;
    }

    if (!sourceId || !session?.user?.email) {
      setFgaCheckResult(null);
      setShouldCallFGA(false);
      return;
    }

    const { isFromAgentsTab, isDirectAccess } = detectNavigationOrigin();

    if (isFromAgentsTab) {
      setShouldCallFGA(false);
    } else if (isDirectAccess) {
      /* direct access - no action */
    } else {
      /* ignored */
    }
  }, [
    sourceId,
    agentId,
    session?.user?.email,
    checkFGARequirement,
    skipFGACheck,
    detectNavigationOrigin,
  ]);

  // Return appropriate data based on FGA requirement
  return {
    // FGA check status
    fgaCheckResult,
    loading,
    error,

    // Smart FGA sources (only populated if FGA is required)
    sources: shouldCallFGA ? fgaSourcesResult.sources : [],
    sourcesLoading: shouldCallFGA ? fgaSourcesResult.loading : false,
    sourcesError: shouldCallFGA ? fgaSourcesResult.error : null,

    // Helper flags
    requiresFGA: fgaCheckResult?.requiresFGA ?? false,
    shouldUseFGA: shouldCallFGA && !skipFGACheck,
    skipFGACheck,

    // Methods
    recheckFGA: () =>
      sourceId ? checkFGARequirement(sourceId) : Promise.resolve(null),
    getSourceNameById: shouldCallFGA
      ? fgaSourcesResult.getSourceNameById
      : () => undefined,
  };
}
