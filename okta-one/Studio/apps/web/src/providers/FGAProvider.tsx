"use client";

import React, {
  createContext,
  useContext,
  useCallback,
  useState,
  useEffect,
} from "react";
import { useAuthContext } from "@/providers/Auth";
// FGA is now handled server-side, this provider is kept for compatibility
import { AppSourceMapping } from "@/types/fga";
import { toast } from "@/components/ui/toast";

export interface FGASource {
  id: string;
  name: string;
  displayName: string;
}

interface FGAContextType {
  sources: FGASource[];
  loading: boolean;
  error: string | null;
  refreshSources: () => void;
  getSourceById: (sourceId: string) => FGASource | undefined;
  getSourceNameById: (sourceId: string) => string | undefined;
  hasAccess: boolean;
}

const FGAContext = createContext<FGAContextType | undefined>(undefined);

export function FGAProvider({ children }: { children: React.ReactNode }) {
  const { session } = useAuthContext();
  const [sources, setSources] = useState<FGASource[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [initialized, setInitialized] = useState(false);

  /**
   * Convert app source mappings to FGA sources for display
   */
  const mapToFGASources = useCallback(
    (mappings: AppSourceMapping[]): FGASource[] => {
      return mappings.map((mapping) => ({
        id: mapping.app_id,
        name: mapping.source_name,
        displayName: mapping.source_name || mapping.app_id,
      }));
    },
    [],
  );

  /**
   * Load available sources for the current user (cached)
   */
  const loadSources = useCallback(async () => {
    if (!session?.user?.email) {
      console.log(
        "⚠️ FGAProvider: No user email found, cannot load FGA sources",
      );
      setSources([]);
      return;
    }

    // Don't reload if already initialized for this session
    if (initialized) {
      console.log("✅ FGAProvider: Sources already loaded, using cache");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      // FGA is now handled server-side via agent filtering
      // This provider is kept for compatibility but returns empty sources
      const allSources: FGASource[] = [];

      console.log("✅ FGAProvider: FGA now handled server-side");
      setSources(allSources);
      setInitialized(true);
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : "Failed to load sources";
      console.error("❌ FGAProvider: Error loading FGA sources:", err);
      setError(errorMessage);

      // Return empty sources if FGA fails - no hardcoded defaults
      setSources([]);
      setInitialized(true);
      console.log(
        "✅ FGAProvider: FGA failed, returning empty sources (no hardcoded defaults)",
      );

      toast.error(`Failed to load FGA sources: ${errorMessage}`);
    } finally {
      setLoading(false);
    }
  }, [session?.user?.email, mapToFGASources, initialized]);

  /**
   * Force refresh sources (clears cache)
   */
  const refreshSources = useCallback(() => {
    console.log("🔄 FGAProvider: Force refreshing sources");
    setInitialized(false);
    loadSources();
  }, [loadSources]);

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

  // Load sources when user session changes (but only once per session)
  useEffect(() => {
    if (session?.user?.email) {
      loadSources();
    } else {
      // Reset when user logs out
      setSources([]);
      setInitialized(false);
    }
  }, [session?.user?.email, loadSources]);

  const value: FGAContextType = {
    sources,
    loading,
    error,
    refreshSources,
    getSourceById,
    getSourceNameById,
    hasAccess: sources.length > 0,
  };

  return <FGAContext.Provider value={value}>{children}</FGAContext.Provider>;
}

export function useFGAContext(): FGAContextType {
  const context = useContext(FGAContext);
  if (context === undefined) {
    throw new Error("useFGAContext must be used within a FGAProvider");
  }
  return context;
}
