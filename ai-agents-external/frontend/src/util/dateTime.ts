// Usage:
//   import { time } from "../util/dateTime";
//
//   time(msg.timestamp).toTime()                          // "2:35 PM"
//   time(msg.timestamp).toDate()                          // "May 23, 2026"
//   time(msg.timestamp).toTime("America/New_York")        // any timezone
//   time("bad input").isValid()                           // false — safe guard

type TimeInput = number | Date | string;

export function time(input: TimeInput) {
    const d = input instanceof Date ? input : new Date(input);
    const date: Date | null = isNaN(d.getTime()) ? null : d;

    return {
        /** Returns `true` when the input parsed to a valid date. Use to guard before formatting. */
        isValid: (): boolean => date !== null,

        /**
         * Formats the time portion only — e.g. `"2:35 PM"`.
         * @param timeZone IANA timezone string (e.g. `"America/New_York"`). Defaults to browser local timezone.
         */
        toTime: (timeZone?: string): string => {
            if (!date) return "—";
            return new Intl.DateTimeFormat(undefined, {
                hour: "numeric",
                minute: "2-digit",
                ...(timeZone ? { timeZone } : {}),
            }).format(date);
        },

        /**
         * Formats the date portion only — e.g. `"May 23, 2026"`.
         * @param timeZone IANA timezone string. Defaults to browser local timezone.
         */
        toDate: (timeZone?: string): string => {
            if (!date) return "—";
            return new Intl.DateTimeFormat(undefined, {
                year: "numeric",
                month: "long",
                day: "numeric",
                ...(timeZone ? { timeZone } : {}),
            }).format(date);
        },
    };
}
