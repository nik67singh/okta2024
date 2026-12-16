// Okta profile attributes Studio sends to Pendo. They are not standard OIDC claims: each
// appears in a token only if Studio's Okta app defines a custom claim with this exact name.
export const PROFILE_ATTRIBUTE_CLAIMS = [
  "department",
  "location",
  "workerType",
] as const;

export type ProfileAttributeClaim = (typeof PROFILE_ATTRIBUTE_CLAIMS)[number];

export type ProfileAttributes = Partial<Record<ProfileAttributeClaim, string>>;

/**
 * Picks the profile attributes out of decoded token claims. Earlier sources win, so the ID
 * token (profile) can be passed before the access token. Blank and non-string values are
 * dropped rather than forwarded.
 */
export function pickProfileAttributes(
  ...sources: (Record<string, unknown> | null | undefined)[]
): ProfileAttributes {
  const attributes: ProfileAttributes = {};
  for (const claim of PROFILE_ATTRIBUTE_CLAIMS) {
    for (const source of sources) {
      const value = source?.[claim];
      if (typeof value === "string" && value.trim()) {
        attributes[claim] = value.trim();
        break;
      }
    }
  }
  return attributes;
}
