import { formatDateTime, getDateTime } from "./format-date-time";

describe("formatDateTime", () => {
  it("formats a UTC timestamp as mm/dd/yyyy, hh:mm AM/PM", () => {
    expect(formatDateTime("2026-03-05T14:30:00Z", "N/A")).toBe(
      "03/05/2026, 02:30 PM",
    );
  });

  it("zero-pads the day, month and hour", () => {
    expect(formatDateTime("2026-01-02T03:04:00Z", "N/A")).toBe(
      "01/02/2026, 03:04 AM",
    );
  });

  it("shows midnight and noon in 12-hour form", () => {
    expect(formatDateTime("2026-06-28T00:05:00Z", "N/A")).toBe(
      "06/28/2026, 12:05 AM",
    );
    expect(formatDateTime("2026-06-28T12:05:00Z", "N/A")).toBe(
      "06/28/2026, 12:05 PM",
    );
  });

  it("converts an offset timestamp to UTC", () => {
    expect(formatDateTime("2026-03-05T14:30:00+00:00", "N/A")).toBe(
      "03/05/2026, 02:30 PM",
    );
    expect(formatDateTime("2026-03-05T14:30:00-05:00", "N/A")).toBe(
      "03/05/2026, 07:30 PM",
    );
  });

  it("reads a timestamp without a timezone as UTC, not browser-local", () => {
    expect(formatDateTime("2026-03-05T14:30:00", "N/A")).toBe(
      "03/05/2026, 02:30 PM",
    );
    expect(formatDateTime("2026-03-05T14:30:00.123456", "N/A")).toBe(
      "03/05/2026, 02:30 PM",
    );
    expect(formatDateTime("2026-03-05 14:30:00", "N/A")).toBe(
      "03/05/2026, 02:30 PM",
    );
  });

  it("returns the fallback for empty or unparseable values", () => {
    expect(formatDateTime(undefined, "N/A")).toBe("N/A");
    expect(formatDateTime(null, "N/A")).toBe("N/A");
    expect(formatDateTime("", "N/A")).toBe("N/A");
    expect(formatDateTime("   ", "N/A")).toBe("N/A");
    expect(formatDateTime("not-a-date", "N/A")).toBe("N/A");
  });
});

describe("getDateTime", () => {
  it("returns epoch milliseconds, treating a naive timestamp as UTC", () => {
    expect(getDateTime("2026-03-05T14:30:00Z")).toBe(
      Date.UTC(2026, 2, 5, 14, 30),
    );
    expect(getDateTime("2026-03-05T14:30:00")).toBe(
      Date.UTC(2026, 2, 5, 14, 30),
    );
  });

  it("returns null for empty or unparseable values", () => {
    expect(getDateTime(undefined)).toBeNull();
    expect(getDateTime("")).toBeNull();
    expect(getDateTime("not-a-date")).toBeNull();
  });
});
