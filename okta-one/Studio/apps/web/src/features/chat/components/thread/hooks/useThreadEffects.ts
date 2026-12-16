import { useEffect, useRef } from "react";
import { toast } from "@/components/ui/toast";

/**
 * Custom hook that manages all side effects for the Thread component
 *
 * This includes:
 * - Error handling and toast notifications
 * - Debug logging for messages (optional)
 * - Any other lifecycle effects
 */
export interface UseThreadEffectsParams {
  // Stream context
  stream: any;
  messages: any[];

  // Error state management
  setErrorMessage: (message: string) => void;
}

export function useThreadEffects(params: UseThreadEffectsParams): void {
  const { stream, messages, setErrorMessage } = params;

  const lastError = useRef<string | undefined>(undefined);

  // Debug logging for messages - currently just silent tracking
  useEffect(() => {
    // Messages updated - silent tracking
    // This can be used for debugging or analytics if needed
  }, [messages, stream.isLoading, stream.error, stream.status]);

  // Error handling effect - manages stream errors and displays toast notifications
  useEffect(() => {
    if (!stream.error) {
      lastError.current = undefined;
      setErrorMessage("");
      return;
    }

    try {
      const message = (stream.error as any).message;
      if (!message || lastError.current === message) {
        // Message has already been logged. do not modify ref, return early.
        return;
      }

      // Message is defined, and it has not been logged yet. Save it, and send the error
      lastError.current = message;
      setErrorMessage(message);

      // Create a description string instead of JSX to avoid TypeScript file issues
      const description = `Error: ${message}`;

      toast.error("An error occurred. Please try again.", {
        description,
        richColors: true,
        closeButton: true,
      });
    } catch {
      // no-op - silently handle any errors in error processing
    }
  }, [stream.error, setErrorMessage]);
}
