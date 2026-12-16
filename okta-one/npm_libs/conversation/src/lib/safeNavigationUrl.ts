interface SafeNavigationUrlOptions {
  allowRootRelative?: boolean;
}

const CONTROL_CHAR_PATTERN = /[\u0000-\u001F\u007F]/;

/**
 * Returns a safe navigation URL for browser sinks.
 * Allows only absolute http(s) URLs, and optionally root-relative paths.
 */
export function toSafeNavigationUrl(
  raw: string | null | undefined,
  opts: SafeNavigationUrlOptions = {}
): string | null {
  if (!raw || typeof raw !== 'string') return null;

  const value = raw.trim();
  if (!value) return null;

  // Reject hidden/control whitespace patterns used to obfuscate schemes.
  if (CONTROL_CHAR_PATTERN.test(value)) return null;
  if (/\s/.test(value)) return null;

  if (opts.allowRootRelative) {
    if (
      value.startsWith('/') &&
      !value.startsWith('//') &&
      !value.startsWith('/\\')
    ) {
      return value;
    }
  }

  if (value.startsWith('//') || value.startsWith('\\')) return null;

  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    return null;
  }

  // Strict allowlist by policy: only web navigation protocols are clickable.
  const protocol = parsed.protocol.toLowerCase();
  if (protocol !== 'http:' && protocol !== 'https:') return null;
  if (!parsed.hostname) return null;

  return parsed.toString();
}
