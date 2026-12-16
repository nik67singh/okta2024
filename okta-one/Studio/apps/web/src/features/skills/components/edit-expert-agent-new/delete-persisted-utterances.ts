import { apiClient, type BulkDeleteUtterancesRequest } from "@/lib/apiClient";

// Matches BulkDeleteUtterancesRequest.utterance_ids maxItems in OpenAPI.
const DELETE_BATCH_SIZE = 500;

type DeletionResult = { acknowledgedIds: string[] } & (
  { success: true } | { success: false; error: unknown }
);

export async function deletePersistedUtterances(
  skillId: string,
  utteranceIds: Readonly<BulkDeleteUtterancesRequest["utterance_ids"]>,
): Promise<DeletionResult> {
  const ids = [...new Set(utteranceIds)];
  const acknowledgedIds: string[] = [];
  try {
    if (ids.length === 1) {
      const result = await apiClient.skills.deleteUtterance({
        skillId,
        utteranceId: ids[0],
      });
      if (!result.success) throw new Error("Utterance deletion failed");
      acknowledgedIds.push(ids[0]);
    } else {
      // Each batch refreshes the same agent embedding; do not run them concurrently.
      for (let offset = 0; offset < ids.length; offset += DELETE_BATCH_SIZE) {
        const batch = ids.slice(offset, offset + DELETE_BATCH_SIZE);
        const result = await apiClient.skills.bulkDeleteUtterances({
          skillId,
          body: { utterance_ids: batch },
        });
        if (!result.success) throw new Error("Utterance deletion failed");
        // Bulk success also acknowledges IDs already absent after a retried request.
        acknowledgedIds.push(...batch);
      }
    }
    return { success: true, acknowledgedIds };
  } catch (error) {
    return { success: false, acknowledgedIds, error };
  }
}
