import { flatEnglishMessages } from "./index";

export function translate(
  key: string,
  values?: Record<string, string | number | Date>,
) {
  const message = flatEnglishMessages[key] ?? key;

  return Object.entries(values ?? {}).reduce(
    (translated, [valueKey, value]) => {
      const formattedValue =
        value instanceof Date ? value.toISOString() : String(value);

      return translated
        .replaceAll(`{{${valueKey}}}`, formattedValue)
        .replaceAll(`{${valueKey}}`, formattedValue);
    },
    message,
  );
}
