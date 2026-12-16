"use client";

// Import focused processor hooks
import { useAgentConfigState } from "./use-agent-config-state";

/**
 * Orchestrator hook for managing agent configurations.
 *
 * Only the state slice survives here — configuration-sidebar/index.tsx reads
 * configurations/toolConfigurations/ragConfigurations/loading/supportedConfigs for its
 * still-live Tools/RAG tabs. The template-agent and PostgreSQL-agent processing paths this
 * hook used to orchestrate were only reachable via configuration-sidebar's agent-config
 * useEffect, which has been disabled since before the legacy Agents feature was removed —
 * removed along with it rather than left calling deleted backend endpoints.
 */
export function useAgentConfigOrchestrator() {
  const {
    configurations,
    setConfigurations,
    toolConfigurations,
    setToolConfigurations,
    ragConfigurations,
    setRagConfigurations,
    availableSpaces,
    setAvailableSpaces,
    supportedConfigs,
    setSupportedConfigs,
    loading,
    setLoading,
    clearState,
  } = useAgentConfigState();

  return {
    configurations,
    setConfigurations,
    toolConfigurations,
    setToolConfigurations,
    ragConfigurations,
    setRagConfigurations,
    availableSpaces,
    setAvailableSpaces,
    supportedConfigs,
    setSupportedConfigs,
    loading,
    setLoading,
    clearState,
  };
}
