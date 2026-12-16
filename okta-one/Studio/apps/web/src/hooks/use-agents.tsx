// Re-export the CRUD operations for backward compatibility
// This maintains existing import paths while using focused hooks

export { useAgentCRUD as useAgents } from "./use-agent-crud";

// Also export the schema utilities for any components that need them
export { useAgentSchemas } from "./use-agent-schemas";
