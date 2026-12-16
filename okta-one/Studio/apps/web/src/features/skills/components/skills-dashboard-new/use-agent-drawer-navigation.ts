import { useCallback, useEffect, useRef, type MouseEvent } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";

export function useAgentDrawerNavigation() {
  const { skill_id: skillId } = useParams<{ skill_id?: string }>();
  const router = useRouter();
  const searchParams = useSearchParams();
  const query = searchParams.toString();
  const listUrl = `/coworker-skills${query ? `?${query}` : ""}`;
  const listRef = useRef<HTMLDivElement>(null);
  const originLink = useRef<HTMLAnchorElement | null>(null);
  const openedUrl = useRef<string | undefined>(undefined);
  const wasOpen = useRef(Boolean(skillId));
  const detailsUrl = useCallback(
    (id: string) =>
      `/coworker-skills/${encodeURIComponent(id)}${query ? `?${query}` : ""}`,
    [query],
  );

  const open = useCallback(
    (event: MouseEvent<HTMLAnchorElement>, id: string) => {
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      )
        return;

      event.preventDefault();
      originLink.current = event.currentTarget;
      openedUrl.current = detailsUrl(id);
      router.push(openedUrl.current, { scroll: false });
    },
    [detailsUrl, router],
  );

  const close = useCallback(() => {
    if (skillId && openedUrl.current === detailsUrl(skillId)) {
      router.back();
    } else {
      router.replace(listUrl, { scroll: false });
    }
  }, [detailsUrl, listUrl, router, skillId]);

  useEffect(() => {
    const shouldRestoreFocus = wasOpen.current && !skillId;
    wasOpen.current = Boolean(skillId);
    if (!shouldRestoreFocus) return;

    // Wait for the drawer's focus trap to release before restoring list focus.
    const frame = requestAnimationFrame(() => {
      const target = originLink.current?.isConnected
        ? originLink.current
        : listRef.current?.querySelector<HTMLElement>("h1, h2, h3, h4, h5, h6");
      if (!target) return;
      if (target !== originLink.current) target.tabIndex = -1;
      target.focus({ preventScroll: true });
    });
    return () => cancelAnimationFrame(frame);
  }, [skillId]);

  return { close, detailsUrl, listRef, open, skillId };
}
