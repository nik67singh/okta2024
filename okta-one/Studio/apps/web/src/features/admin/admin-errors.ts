import { StudioApiError } from "@/lib/apiClient";
import { flatEnglishMessages } from "@/locales";
import { adminTranslations } from "./translations";

/**
 * The text to show for a failed admin action.
 *
 * The API answers with `{ detail: { code, message } }`. Known codes get the console's own
 * localized copy, so the UI never depends on server wording; an unknown code or a
 * non-API error falls back to a generic message rather than leaking a raw payload.
 */
export function getAdminErrorText(error: unknown): string {
  const code = getErrorCode(error);
  if (code && `studio.admin.errors.${code}` in flatEnglishMessages)
    return adminTranslations.errors.byCode(code);
  if (error instanceof StudioApiError && error.status === 403)
    return adminTranslations.errors.byCode("FORBIDDEN");
  return adminTranslations.common.error();
}

function getErrorCode(error: unknown): string | undefined {
  if (!(error instanceof StudioApiError)) return undefined;
  const body = error.body as { detail?: unknown } | undefined;
  const detail = body?.detail;
  if (detail && typeof detail === "object" && "code" in detail) {
    const code = (detail as { code: unknown }).code;
    return typeof code === "string" ? code : undefined;
  }
  return undefined;
}
