import { useEffect, useState } from "react";
import {
  EXPERT_AGENT_NAME_CHECK_DELAY_MS,
  getExpertAgentNameError,
} from "./expert-agent-name";

type NameCheck = {
  name: string;
  skillId?: string;
  isChecking: boolean;
  error?: string;
};

export function useExpertAgentNameAvailability(name: string, skillId?: string) {
  const trimmedName = name.trim();
  const [result, setResult] = useState<NameCheck>();

  useEffect(() => {
    setResult(undefined);
    if (!trimmedName) return;

    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setResult({ name: trimmedName, skillId, isChecking: true });
      try {
        const error = await getExpertAgentNameError(
          trimmedName,
          skillId,
          controller.signal,
        );
        if (!controller.signal.aborted) {
          setResult({ name: trimmedName, skillId, isChecking: false, error });
        }
      } catch {
        // Cancellation is expected when typing continues or the step unmounts.
      }
    }, EXPERT_AGENT_NAME_CHECK_DELAY_MS);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [trimmedName, skillId]);

  const current = result?.name === trimmedName && result.skillId === skillId;
  return {
    error: current ? result.error : undefined,
    isChecking: current ? result.isChecking : false,
  };
}
