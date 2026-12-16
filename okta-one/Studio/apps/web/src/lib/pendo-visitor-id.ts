import { createHmac } from "node:crypto";

/**
 * A Pendo visitor id: HMAC-SHA256 of the normalized email.
 *
 * Keyed rather than a plain hash because emails are guessable — anyone could hash a
 * candidate address and match it against Pendo data. Server-only: the key is a secret.
 */
export function pendoVisitorId(email: string, key: string): string {
  return createHmac("sha256", key)
    .update(email.trim().toLowerCase())
    .digest("hex");
}
