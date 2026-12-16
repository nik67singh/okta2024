// Splits a typed, pasted, or uploaded list into trimmed, non-empty items. Items
// may be separated by commas or line breaks (LF or CRLF), so a one-column CSV
// yields one item per row.
export function splitListValue(value: string): string[] {
  return value
    .split(/[,\r\n]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}
