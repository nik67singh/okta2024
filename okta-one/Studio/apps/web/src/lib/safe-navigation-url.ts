interface SafeNavigationUrlOptions {
  allowRootRelative?: boolean;
}

// Built from char codes (rather than a literal control-char regex range) so
// the source file never embeds raw control bytes on disk — reject hidden
// control chars used to obfuscate schemes.
const CONTROL_CHAR_PATTERN = new RegExp(
  `[${String.fromCharCode(0)}-${String.fromCharCode(31)}${String.fromCharCode(127)}]`,
);

/**
 * Returns a safe navigation URL for browser sinks (e.g. citation links).
 * Allows only absolute http(s) URLs, and optionally root-relative paths.
 */
export function toSafeNavigationUrl(
  raw: string | null | undefined,
  opts: SafeNavigationUrlOptions = {},
): string | null {
  if (!raw || typeof raw !== "string") return null;

  const value = raw.trim();
  if (!value) return null;

  if (CONTROL_CHAR_PATTERN.test(value)) return null;
  if (/\s/.test(value)) return null;

  if (opts.allowRootRelative) {
    if (
      value.startsWith("/") &&
      !value.startsWith("//") &&
      !value.startsWith("/\\")
    ) {
      return value;
    }
  }

  if (value.startsWith("//") || value.startsWith("\\")) return null;

  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    return null;
  }

  const protocol = parsed.protocol.toLowerCase();
  if (protocol !== "http:" && protocol !== "https:") return null;
  if (!parsed.hostname) return null;

  return parsed.toString();
}
