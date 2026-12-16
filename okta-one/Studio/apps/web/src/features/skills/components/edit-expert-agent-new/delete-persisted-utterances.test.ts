import { apiClient } from "@/lib/apiClient";
import { deletePersistedUtterances } from "./delete-persisted-utterances";
import openapi from "../../../../../openapi/ai-studio.openapi.json";

jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    skills: { deleteUtterance: jest.fn(), bulkDeleteUtterances: jest.fn() },
  },
}));

const bulkDelete = jest.mocked(apiClient.skills.bulkDeleteUtterances);
const singleDelete = jest.mocked(apiClient.skills.deleteUtterance);
const idsFor = (count: number) =>
  Array.from({ length: count }, (_, index) => `utterance-${index}`);
beforeEach(() => {
  jest.resetAllMocks();
  bulkDelete.mockResolvedValue({ success: true, deleted_utterance_ids: [] });
  singleDelete.mockResolvedValue({
    success: true,
    utterance_id: "utterance-0",
    utterance_text: "Question",
  });
});

it.each([0, 1, 2, 500, 501, 1000, 3000])(
  "deletes %i unique IDs within the API batch limit",
  async (count) => {
    const ids = idsFor(count);
    const limit =
      openapi.components.schemas.BulkDeleteUtterancesRequest.properties
        .utterance_ids.maxItems;
    expect(await deletePersistedUtterances("agent", ids)).toEqual({
      success: true,
      acknowledgedIds: ids,
    });
    expect(singleDelete).toHaveBeenCalledTimes(count === 1 ? 1 : 0);
    expect(bulkDelete).toHaveBeenCalledTimes(
      count > 1 ? Math.ceil(count / limit) : 0,
    );
    const batches = bulkDelete.mock.calls.map(([request]) => {
      expect(request.skillId).toBe("agent");
      expect(request.body.utterance_ids.length).toBeLessThanOrEqual(limit);
      return request.body.utterance_ids;
    });
    if (count > 1) expect(batches.flat()).toEqual(ids);
    expect(ids).toEqual(idsFor(count));
  },
);

it("deduplicates IDs before batching and acknowledges already absent rows", async () => {
  const ids = idsFor(501);
  expect(await deletePersistedUtterances("agent", [...ids, ...ids])).toEqual({
    success: true,
    acknowledgedIds: ids,
  });
  expect(bulkDelete).toHaveBeenCalledTimes(2);
});

it("waits for each batch before starting the next", async () => {
  let finish!: (
    value: Awaited<ReturnType<typeof apiClient.skills.bulkDeleteUtterances>>,
  ) => void;
  bulkDelete.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const pending = deletePersistedUtterances("agent", idsFor(1001));
  expect(bulkDelete).toHaveBeenCalledTimes(1);
  finish({ success: true, deleted_utterance_ids: [] });
  await expect(pending).resolves.toMatchObject({ success: true });
  expect(bulkDelete).toHaveBeenCalledTimes(3);
});

it("stops on partial failure and retries only unacknowledged IDs", async () => {
  const error = new Error("Network failed");
  bulkDelete
    .mockResolvedValueOnce({ success: true, deleted_utterance_ids: [] })
    .mockRejectedValueOnce(error);
  const ids = idsFor(3000);
  const result = await deletePersistedUtterances("agent", ids);
  expect(result).toEqual({
    success: false,
    acknowledgedIds: ids.slice(0, 500),
    error,
  });
  expect(bulkDelete).toHaveBeenCalledTimes(2);
  const acknowledged = new Set(result.acknowledgedIds);
  const remaining = ids.filter((id) => !acknowledged.has(id));
  await expect(deletePersistedUtterances("agent", remaining)).resolves.toEqual({
    success: true,
    acknowledgedIds: remaining,
  });
  expect(
    bulkDelete.mock.calls
      .slice(2)
      .flatMap(([request]) => request.body.utterance_ids),
  ).toEqual(remaining);
});

it("does not acknowledge a batch whose response reports failure", async () => {
  bulkDelete
    .mockResolvedValueOnce({ success: true, deleted_utterance_ids: [] })
    .mockResolvedValueOnce({ success: false, deleted_utterance_ids: [] });
  const result = await deletePersistedUtterances("agent", idsFor(1001));
  expect(result).toMatchObject({
    success: false,
    acknowledgedIds: idsFor(500),
  });
  expect(bulkDelete).toHaveBeenCalledTimes(2);
});

it("retains all IDs when the first request fails", async () => {
  const error = new Error("Forbidden");
  bulkDelete.mockRejectedValueOnce(error);
  await expect(
    deletePersistedUtterances("agent", idsFor(3000)),
  ).resolves.toEqual({ success: false, acknowledgedIds: [], error });
  expect(bulkDelete).toHaveBeenCalledTimes(1);
});

it("propagates a single-delete failure without acknowledging the ID", async () => {
  const error = new Error("Not found");
  singleDelete.mockRejectedValueOnce(error);
  await expect(deletePersistedUtterances("agent", ["one"])).resolves.toEqual({
    success: false,
    acknowledgedIds: [],
    error,
  });
});
