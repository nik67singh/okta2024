import { trackPendoEvent } from "@/lib/pendo";

const EVENT_NAMES = {
  data_source: "data_source_status_changed",
  data_collection: "data_collection_status_changed",
} as const;

/** Records a UDP data source or collection status transition in Pendo, mirroring the coworker skill event. */
export function trackRagStatusChange(
  objectType: keyof typeof EVENT_NAMES,
  objectId: string,
  previousStatus: string | null | undefined,
  newStatus: string,
) {
  trackPendoEvent(EVENT_NAMES[objectType], {
    object_id: objectId,
    object_type: objectType,
    previous_status: previousStatus ?? null,
    new_status: newStatus,
    timestamp: new Date().toISOString(),
  });
}
