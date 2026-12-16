import { redirect } from "next/navigation";

export type EvalPageSearchParams = Record<
  string,
  string | string[] | undefined
>;

export function redirectEvalPage(path: string, params: EvalPageSearchParams) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    for (const item of Array.isArray(value)
      ? value
      : value === undefined
        ? []
        : [value]) {
      query.append(key, item);
    }
  }
  const search = query.toString();
  redirect(`${path}${search ? `?${search}` : ""}`);
}
