import { useState, useEffect, useCallback } from "react";
import { useAuthContext } from "@/providers/Auth";
// FGA is now handled server-side, this is kept for compatibility
import { FGASource, AppSourceMapping } from "@/types/fga";

// Global cache for FGA sources to prevent multiple API calls
const fgaCache = {
  data: null as FGASource[] | null,
  userEmail: null as string | null,
  loading: false,
  error: null as string | null,
  initialized: false,
};

/**
 * Hook to manage FGA-based sources for the current user with global caching
 */
export function useFGASources() {
  const { session } = useAuthContext();
  const [sources, setSources] = useState<FGASource[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  /**
   * Convert app source mappings to FGA sources for display
   */
  const mapToFGASources = useCallback(
    (mappings: AppSourceMapping[]): FGASource[] => {
      return mappings.map((mapping) => ({
        id: mapping.app_id,
        name: mapping.source_name,
        displayName: mapping.source_name || mapping.app_id, // Fallback to app_id if no source_name
      }));
    },
    [],
  );

  /**
   * Load available sources for the current user (with global caching)
   */
  const loadSources = useCallback(async () => {
    if (!session?.user?.email) {
      return;
    }

    const userEmail = session.user.email;

    // Check if we have cached data for this user
    if (
      fgaCache.data &&
      fgaCache.userEmail === userEmail &&
      fgaCache.initialized
    ) {
      setSources(fgaCache.data);
      setError(fgaCache.error);
      setLoading(false);
      return;
    }

    // Check if another component is already loading for this user
    if (fgaCache.loading && fgaCache.userEmail === userEmail) {
      setLoading(true);
      // Set up polling to check for completion
      const checkCache = () => {
        if (!fgaCache.loading && fgaCache.data) {
          setSources(fgaCache.data);
          setError(fgaCache.error);
          setLoading(false);
        } else if (!fgaCache.loading) {
          // Loading finished but no data, probably an error
          setError(fgaCache.error || "Failed to load sources");
          setLoading(false);
        } else {
          // Still loading, check again
          setTimeout(checkCache, 100);
        }
      };
      setTimeout(checkCache, 100);
      return;
    }

    // Start loading and update global cache state
    fgaCache.loading = true;
    fgaCache.userEmail = userEmail;
    fgaCache.error = null;
    setLoading(true);
    setError(null);

    try {
      // FGA is now handled server-side via agent filtering
      // This hook is kept for compatibility but returns empty sources
      const allSources: FGASource[] = [];

      // Update global cache
      fgaCache.data = allSources;
      fgaCache.initialized = true;

      setSources(allSources);
      setLoading(false);
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : "Failed to load sources";
      console.error("❌ Error loading FGA sources:", err);

      // Update cache with error state
      fgaCache.error = errorMessage;
      setError(errorMessage);

      // Return empty sources if FGA fails - no hardcoded defaults
      const fallbackSources: FGASource[] = [];
      fgaCache.data = fallbackSources;
      fgaCache.initialized = true;
      setSources(fallbackSources);
    } finally {
      fgaCache.loading = false;
      setLoading(false);
    }
  }, [session?.user?.email, mapToFGASources]);

  /**
   * Refresh sources (clears cache and reloads)
   */
  const refreshSources = useCallback(() => {}, [loadSources]);

  /**
   * Get a specific source by ID
   */
  const getSourceById = useCallback(
    (sourceId: string): FGASource | undefined => {
      return sources.find((source: FGASource) => source.id === sourceId);
    },
    [sources],
  );

  /**
   * Get source name by ID (for API calls)
   */
  const getSourceNameById = useCallback(
    (sourceId: string): string | undefined => {
      const source = getSourceById(sourceId);
      return source?.name;
    },
    [getSourceById],
  );

  // Load sources when user session changes
  useEffect(() => {
    loadSources();
  }, [loadSources]);

  return {
    sources,
    loading,
    error,
    refreshSources,
    getSourceById,
    getSourceNameById,
    hasAccess: sources.length > 0,
  };
}
