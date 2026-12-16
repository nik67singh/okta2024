'use client';

import { Navigation } from '@/components/Navigation';
import { Modal } from '@/components/Modal';
import { ChatSearch } from '@/components/ChatSearch';
import {
  getIsFirstTimeLoggingIn,
  setFirstTimeLoginComplete,
  getHasSeenDexOnSlackModal,
  setHasSeenDexOnSlackModal,
} from '@/lib/cookies';
import { FC, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useRouter, usePathname } from 'next/navigation';
import { deleteThread } from '@/app/actions';
import { usePendingTitle } from '../_context/PendingTitleContext';
import { useConnectors } from '../_context/ConnectorsContext';
import { getVisibleConnectorIds } from '../_context/visibleConnectors';
import { FOCUS_COMPOSER_EVENT } from '@/components/UserInput/UserInput';
import { apiFetch } from '@/lib/apiFetch';
import { getSlackAppRedirectUrl } from '@/lib/slack';

const PAGE_SIZE = 20;
// Fallback label for a thread with no generated title yet.
const DEFAULT_TITLE = 'New conversation';

namespace Sidebar {
  export interface Props {
    logoutHandler: () => void;
    user: MeResponse['user'];
  }
}

export const Sidebar: FC<Sidebar.Props> = ({ logoutHandler, user }) => {
  const router = useRouter();
  const pathname = usePathname();
  const { pendingTitleThreadId, setPendingTitleThreadId } = usePendingTitle();
  const { connectors, interactionUris } = useConnectors();
  const visibleConnectorIds = getVisibleConnectorIds(
    connectors,
    interactionUris
  );
  const numberOfConnectedApps = visibleConnectorIds.filter(
    (id) => connectors[id]?.connected
  ).length;
  const [isWelcomeModalOpen, setIsWelcomeModalOpen] = useState(() =>
    getIsFirstTimeLoggingIn()
  );
  // Shown immediately for a returning user who hasn't seen it yet. For a
  // first-time user it stays closed here and opens only after the welcome
  // modal is dismissed (see handleWelcomeModalDismiss), so the two never
  // show at once.
  const [isDexOnSlackModalOpen, setIsDexOnSlackModalOpen] = useState(
    () => !getIsFirstTimeLoggingIn() && !getHasSeenDexOnSlackModal()
  );

  useEffect(() => {
    if (isWelcomeModalOpen) {
      setFirstTimeLoginComplete();
    }
  }, [isWelcomeModalOpen]);

  useEffect(() => {
    if (isDexOnSlackModalOpen) {
      setHasSeenDexOnSlackModal();
    }
  }, [isDexOnSlackModalOpen]);

  const handleWelcomeModalDismiss = () => {
    setIsWelcomeModalOpen(false);
    if (!getHasSeenDexOnSlackModal()) {
      setIsDexOnSlackModalOpen(true);
    }
  };

  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [recents, setRecents] = useState<RecentChat[]>([]);
  const [isLoadingRecents, setIsLoadingRecents] = useState(true);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const offsetRef = useRef(0);
  const isLoadingMoreRef = useRef(false);
  const pollAttemptsRef = useRef<Record<string, number>>({});
  // Sequence counter for non-append fetches. Incremented on every full
  // reload so a slow response from a previous navigation cannot overwrite
  // the result of a later one (stale-overwrite race condition).
  const fetchSeqRef = useRef(0);

  // All setState calls happen inside async callbacks, never synchronously in
  // the effect body, to satisfy the no-synchronous-setState-in-effect rule.
  const fetchRecents = useCallback((offset: number, append: boolean) => {
    const seq = append ? null : ++fetchSeqRef.current;
    apiFetch<RecentsResponse>(
      `/api/recents?limit=${PAGE_SIZE}&offset=${offset}`
    )
      .then(({ recents: incoming = [], hasMore: more = false }) => {
        // Discard non-append responses that arrived out of order.
        if (seq !== null && seq !== fetchSeqRef.current) return;
        setRecents((prev) => {
          if (!append) return incoming;
          const seen = new Set(prev.map((r) => r.id));
          return [...prev, ...incoming.filter((r) => !seen.has(r.id))];
        });
        setHasMore(more);
        offsetRef.current = offset + incoming.length;
      })
      .catch((err) => {
        console.error('[recents] failed to load', err);
      })
      .finally(() => {
        if (append) {
          isLoadingMoreRef.current = false;
          setIsLoadingMore(false);
        } else {
          setIsLoadingRecents(false);
        }
      });
  }, []);

  useEffect(() => {
    offsetRef.current = 0;
    fetchRecents(0, false);
  }, [pathname, fetchRecents]);

  // Threads still awaiting a generated title. Sourced from the persisted
  // `status` returned by the backend (durable across reloads/tabs/devices),
  // plus an optimistic entry for a thread we just created that may not be in
  // `recents` yet. This replaces the old ephemeral-only signal so the loading
  // state behaves consistently instead of intermittently.
  const pendingIds = useMemo(() => {
    const ids = recents.filter((r) => r.status === 'pending').map((r) => r.id);
    if (
      pendingTitleThreadId &&
      !recents.some((r) => r.id === pendingTitleThreadId)
    ) {
      ids.push(pendingTitleThreadId);
    }
    return ids;
  }, [recents, pendingTitleThreadId]);
  const pendingKey = pendingIds.join(',');

  // Once a freshly created thread shows up in `recents` already resolved
  // (fast generation), drop the optimistic placeholder.
  useEffect(() => {
    if (!pendingTitleThreadId) return;
    const known = recents.find((r) => r.id === pendingTitleThreadId);
    if (known && known.status !== 'pending') {
      setPendingTitleThreadId(null);
    }
  }, [recents, pendingTitleThreadId, setPendingTitleThreadId]);

  // Poll every pending thread until its title_status leaves `pending`.
  // Uses recursive setTimeout so each round only fires after the previous
  // fetches settle. A per-thread attempt cap is a client-side safety net so
  // the shimmer always stops even if the backend never patches the status.
  useEffect(() => {
    if (!pendingKey) return;

    const ids = pendingKey.split(',');
    const optimisticId = pendingTitleThreadId;
    const attempts = pollAttemptsRef.current;
    // Reset per-thread counters for this effect run so that an effect
    // re-triggered by an unrelated dep change (e.g. another pending thread
    // resolving) doesn't burn through the remaining attempts budget of a
    // thread that is still being polled.
    ids.forEach((id) => {
      attempts[id] = 0;
    });
    const MAX_ATTEMPTS = 20;
    const INTERVAL_MS = 1500;
    let mounted = true;
    let timeoutId: ReturnType<typeof setTimeout>;

    const resolveItem = (
      id: string,
      title: string | undefined,
      status: TitleStatus
    ) => {
      setRecents((prev) => {
        if (prev.some((r) => r.id === id)) {
          return prev.map((r) =>
            r.id === id ? { ...r, label: title || r.label, status } : r
          );
        }
        return [{ id, label: title || DEFAULT_TITLE, status }, ...prev];
      });
      delete attempts[id];
      if (id === optimisticId) setPendingTitleThreadId(null);
    };

    const check = async () => {
      if (!mounted) return;
      await Promise.all(
        ids.map(async (id) => {
          if (!mounted) return;
          attempts[id] = (attempts[id] ?? 0) + 1;
          const timedOut = attempts[id] >= MAX_ATTEMPTS;
          try {
            const { title, title_status } = await apiFetch<{
              title?: string;
              title_status?: TitleStatus;
            }>(`/api/langgraph/threads/${id}`);
            if (!mounted) return;
            const status: TitleStatus = title_status ?? 'ready';
            if (status !== 'pending') {
              resolveItem(id, title, status);
              return;
            }
          } catch {}
          // Give up after the cap: stop the shimmer (keep current label).
          if (mounted && timedOut) resolveItem(id, undefined, 'ready');
        })
      );

      if (!mounted) return;
      const remaining = ids.filter((id) => (attempts[id] ?? 0) < MAX_ATTEMPTS);
      if (remaining.length > 0) timeoutId = setTimeout(check, INTERVAL_MS);
    };

    timeoutId = setTimeout(check, INTERVAL_MS);
    return () => {
      mounted = false;
      clearTimeout(timeoutId);
    };
  }, [pendingKey, pendingTitleThreadId, setPendingTitleThreadId]);

  // Show an optimistic pending entry for a just-created thread that hasn't
  // appeared in `recents` yet, so the shimmer is visible immediately.
  const displayRecents = useMemo<RecentChat[]>(() => {
    if (
      !pendingTitleThreadId ||
      recents.some((r) => r.id === pendingTitleThreadId)
    ) {
      return recents;
    }
    return [
      {
        id: pendingTitleThreadId,
        label: 'Loading title\u2026',
        status: 'pending',
      },
      ...recents,
    ];
  }, [recents, pendingTitleThreadId]);

  const handleLoadMore = useCallback(() => {
    if (isLoadingMoreRef.current || !hasMore) return;
    isLoadingMoreRef.current = true;
    setIsLoadingMore(true);
    fetchRecents(offsetRef.current, true);
  }, [hasMore, fetchRecents]);

  // Extract thread id from /thread/{id} — undefined on landing page
  const selectedId = pathname.startsWith('/thread/')
    ? pathname.split('/thread/')[1]
    : undefined;

  const handleDelete = async (id: string) => {
    await deleteThread(id);
    setRecents((prev) => prev.filter((r) => r.id !== id));
    if (selectedId === id) router.push('/');
  };

  const handleTryDexOnSlack = () => {
    window.open(getSlackAppRedirectUrl(), '_blank', 'noopener,noreferrer');
  };

  return (
    <>
      <Navigation
        connectedAppsCount={numberOfConnectedApps}
        totalAppsCount={visibleConnectorIds.length}
        isLoading={isLoadingRecents}
        user={user}
        recents={displayRecents}
        logoutHandler={logoutHandler}
        newChatHandler={() => {
          router.push('/');
          // Focus the composer right away. Covers the already-on-landing case
          // (no remount → mount-focus never fires); on a cross-route jump the
          // freshly mounted landing input also focuses itself on mount.
          window.dispatchEvent(new Event(FOCUS_COMPOSER_EVENT));
        }}
        searchHandler={() => setIsSearchOpen(true)}
        connectToolsHandler={() => router.push('/connectors')}
        myTicketsHandler={() => router.push('/tickets')}
        tryDexOnSlackHandler={handleTryDexOnSlack}
        recentChatHandler={(id) => router.push(`/thread/${id}`)}
        deleteHandler={handleDelete}
        selectedId={selectedId}
        onLoadMore={handleLoadMore}
        isLoadingMore={isLoadingMore}
        hasMore={hasMore}
        isCollapsible
      />
      <ChatSearch
        isOpen={isSearchOpen}
        onClose={() => setIsSearchOpen(false)}
        recents={recents}
        onSelect={(id) => {
          setIsSearchOpen(false);
          router.push(`/thread/${id}`);
        }}
      />
      <Modal.Welcome
        isOpen={isWelcomeModalOpen}
        onClose={handleWelcomeModalDismiss}
        onNext={() => {
          handleWelcomeModalDismiss();
          router.push('/connectors');
        }}
        userName={user?.name}
      />
      <Modal.DexOnSlack
        isOpen={isDexOnSlackModalOpen}
        onClose={() => setIsDexOnSlackModalOpen(false)}
        onTryDexOnSlack={() => {
          setIsDexOnSlackModalOpen(false);
          handleTryDexOnSlack();
        }}
      />
    </>
  );
};
