/** The shared Studio formatter now lives in `@/lib/format-date-time` (BTGAI-3444); these
 * aliases keep the existing skills imports working. */
export {
  formatDateTime as formatDate,
  getDateTime,
} from "@/lib/format-date-time";
