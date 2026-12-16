import { translate } from "@/locales/translator";

export const resultText = (
  key: string,
  values?: Record<string, string | number>,
) => translate(`studio.evalNew.session.${key}`, values);
export const percent = (value: number | null | undefined) =>
  value == null
    ? resultText("missing")
    : new Intl.NumberFormat(undefined, {
        style: "percent",
        maximumFractionDigits: 0,
      }).format(value);

export const resultCount = (
  kind: "agents" | "questions",
  count: number | undefined,
) =>
  count == null
    ? resultText(`${kind}Unavailable`)
    : resultText(`${kind}${count === 1 ? "One" : "Many"}`, { count });
