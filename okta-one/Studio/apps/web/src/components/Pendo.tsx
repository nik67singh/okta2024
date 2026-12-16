"use client";

import { useEffect, useRef, useState } from "react";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import {
  loadPendoAgent,
  setPendoVisitorMetadata,
  stopPendo,
} from "@/lib/pendo";
import type { ProfileAttributes } from "@/lib/okta-profile-attributes";

interface PendoIdentity {
  visitorId: string;
  profileAttributes: ProfileAttributes;
}

/**
 * Loads Pendo and identifies the signed-in Studio user. Renders nothing.
 *
 * No raw PII leaves the browser: the visitor id is an HMAC of the user's email, computed
 * server-side by /api/pendo/identity because the key is a secret. Initialization waits for
 * the RBAC access payload so the first identify already carries the user's role. The same
 * route returns the Okta profile attributes (department, location, workerType) captured at
 * sign-in; a claim Okta does not send is omitted, not sent empty.
 */
export function Pendo() {
  const { user } = useAuthContext();
  const { access } = useCapabilityContext();
  const [identity, setIdentity] = useState<PendoIdentity | null>(null);
  const initialized = useRef(false);
  const sentFor = useRef<string | null>(null);

  const email = user?.email;
  useEffect(() => {
    setIdentity(null);
    if (!email) return;

    const controller = new AbortController();
    fetch("/api/pendo/identity", {
      cache: "no-store",
      signal: controller.signal,
    })
      .then((response) => (response.ok ? response.json() : null))
      .then((body: Partial<PendoIdentity> | null) => {
        if (!body?.visitorId) return;
        setIdentity({
          visitorId: body.visitorId,
          profileAttributes: body.profileAttributes ?? {},
        });
      })
      .catch(() => {
        // Analytics must never break the app; without an id Pendo simply stays off.
      });
    return () => {
      controller.abort();
      // Signing out (AuthGuard redirects client-side, so the agent survives), switching
      // user, or unmounting: nothing more may be attributed to this visitor.
      if (sentFor.current !== null) {
        initialized.current = stopPendo();
        sentFor.current = null;
      }
    };
  }, [email]);

  const role = access?.effectiveRole ?? null;
  const isReviewer = access?.isReviewer ?? false;
  useEffect(() => {
    if (!identity || !access) return;

    const metadata = {
      role,
      is_reviewer: isReviewer,
      ...identity.profileAttributes,
    };
    const options = { visitor: { id: identity.visitorId, ...metadata } };
    const key = JSON.stringify(options);
    if (sentFor.current === key) return;

    loadPendoAgent();
    if (!initialized.current) {
      window.pendo?.initialize?.(options);
      initialized.current = true;
    } else {
      // Back after a stop, or the same user's role changed (e.g. a Super Admin assuming one).
      window.pendo?.startSendingEvents?.();
      window.pendo?.identify?.(options);
    }
    setPendoVisitorMetadata(metadata);
    sentFor.current = key;
  }, [identity, access, role, isReviewer]);

  return null;
}
