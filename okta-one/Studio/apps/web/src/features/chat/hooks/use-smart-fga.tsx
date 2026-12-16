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
 * Hook to intelligently check if FGA is required for a specific agent
 * Only calls FGA APIs if the agent actually requires FGA permissions
 */
export function useSmartFGA(sourceId: string | null, agentId: string | null) {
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
   * Check if a specific agent requires FGA permissions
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

  // Check FGA requirement when sourceId changes (but not for direct agentId)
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

    checkFGARequirement(sourceId);
  }, [
    sourceId,
    agentId,
    session?.user?.email,
    checkFGARequirement,
    skipFGACheck,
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
