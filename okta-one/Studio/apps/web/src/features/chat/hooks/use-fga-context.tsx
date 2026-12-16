"use client";

// For now, let's create a stub that matches the existing interface
// We'll gradually migrate to use the centralized FGAProvider later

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

// For now, return null to indicate we're not using the context yet
// This allows us to safely import the hook without breaking existing functionality
export function useFGAContext(): FGAContextType | null {
  // TODO: Once FGAProvider is properly integrated, use:
  // const context = useContext(FGAContext);
  // if (context === undefined) {
  //   throw new Error('useFGAContext must be used within a FGAProvider');
  // }
  // return context;

  return null;
}
