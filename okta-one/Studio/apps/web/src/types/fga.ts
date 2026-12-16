/**
 * Type definitions for FGA-based source management
 */

export interface AppSourceMapping {
  app_id: string;
  source_name: string;
}

export interface FGASource {
  id: string; // app_id
  name: string; // source_name for display
  displayName: string; // formatted display name
}

export interface FGAStreamPayload {
  assistant_id: string;
  input: {
    messages: Array<{
      role: string;
      content: string;
    }>;
    source: string; // The source name from FGA
  };
  config?: {
    configurable?: {
      source_name?: string;
    };
  };
}
