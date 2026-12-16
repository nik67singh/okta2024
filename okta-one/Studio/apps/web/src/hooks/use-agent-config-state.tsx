import { useState, useCallback } from "react";
import {
  ConfigurableFieldMCPMetadata,
  ConfigurableFieldRAGMetadata,
  ConfigurableFieldUIMetadata,
} from "@/types/configurable";

/**
 * Custom hook for managing agent configuration state.
 * Handles all stateful values for agent configurations.
 */
export function useAgentConfigState() {
  const [configurations, setConfigurations] = useState<
    ConfigurableFieldUIMetadata[]
  >([]);
  const [toolConfigurations, setToolConfigurations] = useState<
    ConfigurableFieldMCPMetadata[]
  >([]);
  const [ragConfigurations, setRagConfigurations] = useState<
    ConfigurableFieldRAGMetadata[]
  >([]);
  const [availableSpaces, setAvailableSpaces] = useState<
    Array<{ id: string; name: string }>
  >([]);
  const [supportedConfigs, setSupportedConfigs] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);

  const clearState = useCallback(() => {
    setConfigurations([]);
    setToolConfigurations([]);
    setRagConfigurations([]);
    setAvailableSpaces([]);
    setLoading(false);
  }, []);

  return {
    // State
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

    // Actions
    clearState,
  };
}
