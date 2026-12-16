/**
 * Joins Next.js catch-all route segments into a path safe to interpolate
 * into an upstream proxy URL. Returns null if any segment is `.` or `..`,
 * empty, or contains a `/` (which would introduce a segment boundary the
 * router didn't parse).
 *
 * Segments here are already URL-decoded by Next.js's router before this
 * runs, so `%2E%2E` and `..` both arrive as the literal string `".."` —
 * there is no encoding form of a traversal segment left to smuggle past
 * this check.
 *
 * The validated segments are then re-encoded with `encodeURIComponent`
 * before joining. This is required, not optional: a segment containing a
 * raw `?`, `#`, or space is otherwise reinterpreted by the URL parser once
 * concatenated into the upstream URL string (a `?` truncates the intended
 * path and starts a query string, letting the caller inject one; `#`
 * truncates it as a fragment). Encoding after validation — rather than
 * before, as a prior version of this proxy did — is safe from
 * double-encoding an already-percent-encoded input like "%40": Next.js's
 * router decodes the raw URL once before segments reach this function, so
 * `segment` here is already a fully-decoded string, and re-encoding it once
 * for the new outbound request is the correct single encode/decode pair for
 * that hop, not a second pass over the same encoding.
 * See BTGAI-2751 / BTVULN-935.
 */
export function safeJoinProxyPath(segments: string[]): string | null {
  const safeSegments: string[] = [];
  for (const segment of segments) {
    if (segment === "") return null;
    if (segment.includes("/") || segment.includes("\\")) return null;
    // Decode defensively even though Next.js already decodes route params —
    // a double-encoded segment (%252E%252E, or %2F for a smuggled "/") or a
    // future router change that stops decoding must not silently reopen
    // this. An undecodable segment (malformed percent-escape) is itself
    // grounds for rejection.
    let decoded: string;
    try {
      decoded = decodeURIComponent(segment);
    } catch {
      return null;
    }
    if (decoded === "." || decoded === "..") return null;
    if (decoded.includes("/") || decoded.includes("\\")) return null;
    safeSegments.push(encodeURIComponent(decoded));
  }
  return safeSegments.join("/");
}
