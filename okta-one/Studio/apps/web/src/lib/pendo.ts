import { useSyncExternalStore } from "react";

// Public Pendo app key: it ships in every page's script URL, so it is not a secret. One
// Pendo app covers every environment.
export const PENDO_APP_ID = "56d01eb9-fb1a-4bf3-bdf1-1047cc9915cf";

const PENDO_METHODS = [
  "initialize",
  "identify",
  "updateOptions",
  "pageLoad",
  "track",
  "trackAgent",
] as const;

type PendoMethod = (typeof PENDO_METHODS)[number];

// Only the real agent has these; the snippet does not stub them.
type PendoAgentOnlyMethod =
  "stopSendingEvents" | "startSendingEvents" | "clearSession";

type PendoAgent = Partial<
  Record<PendoMethod | PendoAgentOnlyMethod, (...args: unknown[]) => void>
> & {
  _q?: unknown[][];
};

type PendoEventProperties = Record<string, string | number | boolean | null>;

// The current visitor's metadata, copied into every track event. Pendo only keeps a
// visitor's latest metadata and joins it at query time, so without this a past event would
// report today's role or department rather than the one the user had when it happened.
let visitorMetadata: PendoEventProperties | null = null;

const activeListeners = new Set<() => void>();

function notifyActiveListeners() {
  for (const listener of activeListeners) listener();
}

/** Set by <Pendo /> each time it identifies the visitor; null once it stops. */
export function setPendoVisitorMetadata(metadata: PendoEventProperties | null) {
  visitorMetadata = metadata;
  notifyActiveListeners();
}

function subscribeToPendoActive(listener: () => void) {
  activeListeners.add(listener);
  return () => activeListeners.delete(listener);
}

/**
 * Whether Pendo is on: <Pendo /> has identified the visitor and not stopped since. False while
 * the identity is loading, when it failed, and after sign-out, so UI that only works through
 * Pendo (such as a guide launcher) can hide itself.
 */
export function usePendoActive(): boolean {
  return useSyncExternalStore(
    subscribeToPendoActive,
    () => visitorMetadata !== null,
    () => false,
  );
}

declare global {
  interface Window {
    pendo?: PendoAgent;
  }
}

/**
 * Pendo's install snippet, minus the inline <script>: stubs the agent's methods so calls
 * made before pendo.js arrives are queued, then injects the agent script once.
 */
export function loadPendoAgent(appId: string = PENDO_APP_ID) {
  const pendo: PendoAgent = (window.pendo = window.pendo ?? {});
  const queue = (pendo._q = pendo._q ?? []);
  for (const method of PENDO_METHODS) {
    pendo[method] =
      pendo[method] ??
      ((...args: unknown[]) => {
        // initialize must run before anything queued ahead of it.
        queue[method === "initialize" ? "unshift" : "push"]([method, ...args]);
      });
  }

  if (document.querySelector("script[data-pendo-agent]")) return;
  const script = document.createElement("script");
  script.async = true;
  script.src = `https://cdn.pendo.io/agent/static/${appId}/pendo.js`;
  script.dataset.pendoAgent = "true";
  document.head.appendChild(script);
}

/**
 * Stops Pendo from attributing anything further to the current visitor. Returns whether the
 * agent had already started; if it had not, the queued calls (including initialize) are
 * dropped instead, so the next identity must initialize again.
 */
export function stopPendo(): boolean {
  setPendoVisitorMetadata(null);
  const pendo = window.pendo;
  if (!pendo) return false;
  if (!pendo.stopSendingEvents) {
    // Empty in place: the stubs hold a reference to this array.
    pendo._q?.splice(0);
    return false;
  }
  pendo.stopSendingEvents();
  pendo.clearSession?.();
  return true;
}

/**
 * Sends a Pendo track event, tagged with the current visitor and a snapshot of their
 * metadata. The event's own properties win on a name clash. A no-op until <Pendo /> has
 * loaded the agent, so callers never need to check whether Pendo is on.
 */
export function trackPendoEvent(
  name: string,
  properties: PendoEventProperties,
) {
  if (typeof window === "undefined") return;
  window.pendo?.track?.(name, { ...visitorMetadata, ...properties });
}
