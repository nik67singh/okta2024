import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigationGuard } from "next-navigation-guard";
import { apiClient } from "@/lib/apiClient";
import type { ExpertAgentDraft } from "../create-expert-agent-new/types";
import {
  normalizeCollisionMatches,
  type UtteranceCollisionMatches,
} from "./collision-matches";
import { editExpertAgentNewTranslations as t } from "./translations";
import { getEditStepUrl } from "./step-routing";

function warnBeforeUnload(event: BeforeUnloadEvent) {
  event.preventDefault();
  event.returnValue = "";
}

export function useCollisionCheck(skillId: string) {
  const [isChecking, setIsChecking] = useState(false);
  const [error, setError] = useState<string>();
  const [matches, setMatches] = useState<UtteranceCollisionMatches>({});
  const [hasChecked, setHasChecked] = useState(false);
  const [notification, setNotification] = useState<{
    agentName: string;
    detailsUrl: string;
  } | null>(null);
  const dismissNotification = useCallback(() => setNotification(null), []);
  const requestRef = useRef<symbol | null>(null);
  const requestPathRef = useRef("");
  const guard = useNavigationGuard({
    enabled: ({ to, type }) => {
      if (!requestRef.current || type === "beforeunload") return false;
      if (type === "refresh") return true;
      const destination = new URL(to, window.location.href);
      return (
        destination.origin !== window.location.origin ||
        destination.pathname !== requestPathRef.current
      );
    },
  });
  const { active, accept, reject } = guard;

  useEffect(() => {
    setIsChecking(false);
    setMatches({});
    setHasChecked(false);
    setError(undefined);
    setNotification(null);
    return () => {
      requestRef.current = null;
      window.removeEventListener("beforeunload", warnBeforeUnload);
    };
  }, [skillId]);

  useEffect(() => {
    if (!isChecking && active) reject();
  }, [active, reject, isChecking]);

  const check = useCallback(
    async (draft: ExpertAgentDraft) => {
      if (requestRef.current) return;
      const request = Symbol("collision-check");
      requestRef.current = request;
      requestPathRef.current = window.location.pathname;
      const utterances = [...draft.utterances];
      const detailsUrl = getEditStepUrl(window.location.href, "utterances");
      window.addEventListener("beforeunload", warnBeforeUnload);
      setIsChecking(true);
      setHasChecked(false);
      setMatches({});
      setError(undefined);
      setNotification(null);
      try {
        const result = await apiClient.skills.checkCollisions({
          skill_id: skillId,
          skill_name: draft.skillName,
          skill_description: draft.description,
          utterances,
        });
        if (requestRef.current !== request) return;
        setMatches(
          normalizeCollisionMatches(result.utterance_collisions, utterances),
        );
        setHasChecked(true);
        setNotification({ agentName: draft.skillName, detailsUrl });
      } catch {
        if (requestRef.current === request) setError(t.collision.checkFailed());
      } finally {
        if (requestRef.current === request) {
          requestRef.current = null;
          window.removeEventListener("beforeunload", warnBeforeUnload);
          setIsChecking(false);
        }
      }
    },
    [skillId],
  );

  const leave = useCallback(() => {
    requestRef.current = null;
    window.removeEventListener("beforeunload", warnBeforeUnload);
    accept();
  }, [accept]);

  return {
    isChecking,
    error,
    notification,
    dismissNotification,
    matches,
    setMatches,
    hasChecked,
    setHasChecked,
    check,
    guard,
    leave,
  };
}
