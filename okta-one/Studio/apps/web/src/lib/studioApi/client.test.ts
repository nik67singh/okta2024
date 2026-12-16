import { apiClient } from "@/lib/apiClient";
import * as skillsApi from "@/lib/generated/studio/skills/skills";
import * as evalApi from "@/lib/generated/studio/eval/eval";
import * as usersApi from "@/lib/generated/studio/users/users";
import * as ragApi from "@/lib/generated/studio/rag/rag";
import * as reviewerChatApi from "@/lib/generated/studio/reviewer-chat/reviewer-chat";
import { useMutation, useQuery } from "@tanstack/react-query";
import { StudioApiError } from "./studioFetch";

jest.mock("@langchain/langgraph-sdk", () => ({
  Client: jest.fn(),
}));

jest.mock("@tanstack/react-query", () => ({
  useMutation: jest.fn(),
  useQuery: jest.fn(),
}));

jest.mock("@/lib/generated/studio/agents/agents", () => ({}));
jest.mock("@/lib/generated/studio/collections/collections", () => ({}));
jest.mock("@/lib/generated/studio/eval/eval", () => ({
  evalListDatasetsApiEvalDatasetsGet: jest.fn(),
  evalUploadDatasetApiEvalDatasetsUploadPost: jest.fn(),
  evalUpdateDatasetApiEvalDatasetsDatasetIdExamplesPut: jest.fn(),
  evalDatasetExperimentsApiEvalDatasetsDatasetIdExperimentsGet: jest.fn(),
  evalExperimentResultsApiEvalExperimentsSessionIdResultsGet: jest.fn(),
  evalExperimentDetailedResultsApiEvalExperimentsSessionIdDetailedResultsGet:
    jest.fn(),
  evalRunRoutingApiEvalRunRoutingPost: jest.fn(),
  evalRerunApiEvalExperimentsEvalIdRerunPost: jest.fn(),
  evalStatusApiEvalStatusEvalIdGet: jest.fn(),
  evalCancelApiEvalCancelEvalIdPost: jest.fn(),
  evalDatasetQuestionsApiEvalDatasetsDatasetIdQuestionsGet: jest.fn(),
}));
jest.mock("@/lib/generated/studio/rag/rag", () => ({
  getCollectionApiRagCollectionsCollectionIdGet: jest.fn(),
  listDataSourcesApiRagDataSourcesGet: jest.fn(),
}));
jest.mock("@/lib/generated/studio/rag-proxy/rag-proxy", () => ({}));
jest.mock("@/lib/generated/studio/rbac/rbac", () => ({}));
jest.mock("@/lib/generated/studio/reviewer-chat/reviewer-chat", () => ({
  createReviewerThreadApiReviewerChatThreadsPost: jest.fn(),
  getStreamReviewerRunApiReviewerChatThreadsThreadIdRunsStreamPostUrl: jest.fn(
    (threadId: string) => `/api/reviewer-chat/threads/${threadId}/runs/stream`,
  ),
}));
jest.mock("@/lib/generated/studio/tools/tools", () => ({}));
jest.mock("@/lib/generated/studio/users/users", () => ({
  searchOktaUsersApiUsersSearchGet: jest.fn(),
}));
jest.mock("@/lib/generated/studio/skills/skills", () => ({
  checkSkillNameExistsApiSkillsNameExistsHead: jest.fn(),
  addSkillToolApiSkillsSkillIdToolsPost: jest.fn(),
  removeSkillToolApiSkillsSkillIdToolsToolIdDelete: jest.fn(),
  checkSkillCollisionsApiSkillsCheckCollisionsPost: jest.fn(),
  editSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdPatch: jest.fn(),
  deleteSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdDelete: jest.fn(),
  bulkDeleteSkillUtterancesApiSkillsSkillIdUtterancesBulkDeletePost: jest.fn(),
  createSkillApiSkillsPost: jest.fn(),
  generateUtterancesApiSkillsGenerateUtterancesPost: jest.fn(),
  getAllSkillsApiSkillsGet: jest.fn(),
  getSkillCategoriesApiSkillsCategoriesGet: jest.fn(),
  getSkillPromptApiSkillsSkillIdPromptGet: jest.fn(),
}));

const mockUseMutation = useMutation as jest.Mock;
const mockUseQuery = useQuery as jest.Mock;
const mockCreateSkill = skillsApi.createSkillApiSkillsPost as jest.Mock;
const mockCheckSkillCollisions =
  skillsApi.checkSkillCollisionsApiSkillsCheckCollisionsPost as jest.Mock;
const mockGenerateUtterances =
  skillsApi.generateUtterancesApiSkillsGenerateUtterancesPost as jest.Mock;
const mockGetAllSkills = skillsApi.getAllSkillsApiSkillsGet as jest.Mock;
const mockGetSkillCategories =
  skillsApi.getSkillCategoriesApiSkillsCategoriesGet as jest.Mock;
const mockGetSkillPrompt =
  skillsApi.getSkillPromptApiSkillsSkillIdPromptGet as jest.Mock;
const mockListDatasets =
  evalApi.evalListDatasetsApiEvalDatasetsGet as jest.Mock;
const mockUploadDataset =
  evalApi.evalUploadDatasetApiEvalDatasetsUploadPost as jest.Mock;
const mockUpdateDataset =
  evalApi.evalUpdateDatasetApiEvalDatasetsDatasetIdExamplesPut as jest.Mock;
const mockDatasetExperiments =
  evalApi.evalDatasetExperimentsApiEvalDatasetsDatasetIdExperimentsGet as jest.Mock;
const mockResults =
  evalApi.evalExperimentResultsApiEvalExperimentsSessionIdResultsGet as jest.Mock;
const mockDetailedResults =
  evalApi.evalExperimentDetailedResultsApiEvalExperimentsSessionIdDetailedResultsGet as jest.Mock;
const mockRunRouting = evalApi.evalRunRoutingApiEvalRunRoutingPost as jest.Mock;
const mockStatus = evalApi.evalStatusApiEvalStatusEvalIdGet as jest.Mock;
const mockCancel = evalApi.evalCancelApiEvalCancelEvalIdPost as jest.Mock;

describe("apiClient facade", () => {
  it("creates reviewer threads through the generated operation", async () => {
    const operation = jest.mocked(
      reviewerChatApi.createReviewerThreadApiReviewerChatThreadsPost,
    );
    operation.mockResolvedValue({
      data: { thread_id: "thread-1" },
      status: 200,
      headers: new Headers(),
    });

    await expect(
      apiClient.reviewerChat.createThread({ prompt: "hello" }),
    ).resolves.toEqual({ thread_id: "thread-1" });
    expect(operation).toHaveBeenCalledWith({ prompt: "hello" });
  });

  it("validates questions and forwards pagination and cancellation to the generated operation", async () => {
    const operation = jest.mocked(
      evalApi.evalDatasetQuestionsApiEvalDatasetsDatasetIdQuestionsGet,
    );
    operation.mockResolvedValue({
      data: [{ id: "q", inputs: { input: "Question" } }],
      status: 200,
      headers: new Headers(),
    });
    const signal = new AbortController().signal;
    await expect(
      apiClient.eval.questions({
        datasetId: "dataset",
        params: { offset: 20, limit: 20 },
        signal,
      }),
    ).resolves.toHaveLength(1);
    expect(operation).toHaveBeenLastCalledWith(
      "dataset",
      { offset: 20, limit: 20 },
      { signal },
    );
    operation.mockResolvedValue({
      data: [{ id: 1 }],
      status: 200,
      headers: new Headers(),
    });
    await expect(
      apiClient.eval.questions({ datasetId: "dataset" }),
    ).rejects.toThrow();
  });

  it("polls running evaluations and stops after completion, errors or cancellation", async () => {
    apiClient.eval.useRunStatus("job");
    const options = mockUseQuery.mock.calls.at(-1)![0];
    expect(options.queryKey).toEqual(["studio", "eval", "status", "job"]);
    expect(options.refetchInterval({ state: { data: undefined } })).toBe(5000);
    expect(
      options.refetchInterval({ state: { data: { status: "running" } } }),
    ).toBe(5000);
    for (const status of ["completed", "error", "cancelled", "failed", "done"])
      expect(options.refetchInterval({ state: { data: { status } } })).toBe(
        false,
      );
    mockStatus.mockResolvedValue({
      data: {
        eval_id: "job",
        status: "running",
        total: 10,
        completed: 2,
        permissions: { canCancel: false },
      },
      status: 200,
      headers: new Headers(),
    });
    const signal = new AbortController().signal;
    expect((await options.queryFn({ signal })).permissions.canCancel).toBe(
      false,
    );
    expect(mockStatus).toHaveBeenLastCalledWith("job", { signal });
  });

  it("uses session IDs for metrics and preserves a completion-wins cancellation response", async () => {
    apiClient.eval.useExperimentMetrics("session");
    const options = mockUseQuery.mock.calls.at(-1)![0];
    expect(options.queryKey).toEqual(["studio", "eval", "metrics", "session"]);
    mockResults.mockResolvedValue({
      data: { metrics: { correctness: 0 } },
      status: 200,
      headers: new Headers(),
    });
    const signal = new AbortController().signal;
    expect((await options.queryFn({ signal })).metrics.correctness).toBe(0);
    expect(mockResults).toHaveBeenLastCalledWith("session", undefined, {
      signal,
    });
    mockCancel.mockResolvedValue({
      data: { status: "completed" },
      status: 200,
      headers: new Headers(),
    });
    await expect(apiClient.eval.cancelRun("eval-job")).resolves.toEqual({
      status: "completed",
    });
    expect(mockCancel).toHaveBeenLastCalledWith("eval-job");
  });
  it("loads validated question results with cancellation and active-only polling", async () => {
    const request = jest.mocked(
      evalApi.evalExperimentDetailedResultsApiEvalExperimentsSessionIdDetailedResultsGet,
    );
    request.mockResolvedValue({
      data: { session_id: "session", total_runs: 0, runs: [] },
      status: 200,
      headers: new Headers(),
    });
    apiClient.eval.useExperimentDetails("session", true);
    const options = mockUseQuery.mock.calls.at(-1)![0];
    const signal = new AbortController().signal;
    expect(await options.queryFn({ signal })).toMatchObject({ runs: [] });
    expect(request).toHaveBeenLastCalledWith(
      "session",
      { limit: 500, offset: 0 },
      { signal },
    );
    expect(options.refetchInterval).toBe(5000);
    apiClient.eval.useExperimentDetails("session", false);
    expect(mockUseQuery.mock.calls.at(-1)![0].refetchInterval).toBe(false);
  });

  it("refreshes the experiments list fast while a run is live and slowly otherwise (BTGAI-3771)", () => {
    apiClient.eval.useDatasetExperiments("dataset", 0, 20);
    const { refetchInterval } = mockUseQuery.mock.calls.at(-1)![0];
    const poll = (rows?: { status?: string | null }[]) =>
      refetchInterval({ state: { data: rows } });

    for (const status of ["queued", "running", "cancelling"])
      expect(poll([{ status: "completed" }, { status }])).toBe(5_000);
    // Nothing live, an empty list and no data yet still poll, so another user's new run appears.
    expect(poll([{ status: "completed" }, { status: "error" }])).toBe(30_000);
    expect(poll([])).toBe(30_000);
    expect(poll(undefined)).toBe(30_000);
  });

  it("refreshes the experiments list fast while the caller's own run is live, though it has no session yet", () => {
    apiClient.eval.useDatasetExperiments("dataset", 0, 20, { isRunLive: true });
    const { refetchInterval } = mockUseQuery.mock.calls.at(-1)![0];
    expect(refetchInterval({ state: { data: [] } })).toBe(5_000);
    expect(
      refetchInterval({ state: { data: [{ status: "completed" }] } }),
    ).toBe(5_000);
    apiClient.eval.useDatasetExperiments("dataset", 0, 20, {
      isRunLive: false,
    });
    expect(
      mockUseQuery.mock.calls.at(-1)![0].refetchInterval({
        state: { data: [] },
      }),
    ).toBe(30_000);
  });

  it("finds session metadata through small API pages instead of requesting 1000", async () => {
    mockDatasetExperiments
      .mockResolvedValueOnce({
        data: Array.from({ length: 20 }, (_, index) => ({
          id: `other-${index}`,
        })),
        status: 200,
        headers: new Headers(),
      })
      .mockResolvedValueOnce({
        data: [{ id: "target", created_by: "builder" }],
        status: 200,
        headers: new Headers(),
      });
    apiClient.eval.useExperimentMetadata("target", "dataset");
    const options = mockUseQuery.mock.calls.at(-1)![0];
    const signal = new AbortController().signal;
    expect(await options.queryFn({ signal })).toMatchObject({ id: "target" });
    expect(mockDatasetExperiments).toHaveBeenLastCalledWith(
      "dataset",
      { offset: 20, limit: 20 },
      { signal },
    );
    expect(
      options.refetchInterval({ state: { data: { status: "completed" } } }),
    ).toBe(false);
    apiClient.eval.useExperimentMetadata("target");
    expect(mockUseQuery.mock.calls.at(-1)![0].enabled).toBe(false);
  });

  it("does not keep polling an unrelated stored evaluation", () => {
    apiClient.eval.useRunStatus("stored", true, "expected-session");
    const options = mockUseQuery.mock.calls.at(-1)![0];
    expect(
      options.refetchInterval({
        state: { data: { status: "running", experiment_id: "other-session" } },
      }),
    ).toBe(false);
    expect(
      options.refetchInterval({
        state: {
          data: { status: "running", experiment_id: "expected-session" },
        },
      }),
    ).toBe(5000);
  });

  it("gets a validated UDP collection and forwards cancellation", async () => {
    const get = jest.mocked(
      ragApi.getCollectionApiRagCollectionsCollectionIdGet,
    );
    const data = {
      id: "collection",
      name: "Support",
      data_source_ids: ["source", "source"],
    };
    get.mockResolvedValue({ data, status: 200, headers: new Headers() });
    const signal = new AbortController().signal;
    await expect(
      apiClient.rag.getCollection({ collectionId: "collection" }, signal),
    ).resolves.toEqual(data);
    expect(get).toHaveBeenLastCalledWith("collection", { signal });
    apiClient.rag.useGetCollection({ collectionId: "collection" });
    const options = mockUseQuery.mock.calls.at(-1)![0];
    expect(options.queryKey).toEqual([
      "studio",
      "rag",
      "collection",
      "collection",
    ]);
    await options.queryFn({ signal });
    expect(get).toHaveBeenLastCalledWith("collection", { signal });
  });

  it.each([
    null,
    {},
    { id: "wrong", name: "Support", data_source_ids: [] },
    { id: "collection", name: "Support" },
    { id: "collection", name: "Support", data_source_ids: [null] },
  ])("rejects malformed UDP data: %j", async (data) => {
    jest
      .mocked(ragApi.getCollectionApiRagCollectionsCollectionIdGet)
      .mockResolvedValue({ data, status: 200, headers: new Headers() });
    await expect(
      apiClient.rag.getCollection({ collectionId: "collection" }),
    ).rejects.toThrow("collection response was invalid");
  });

  it("does not fetch a collection without an ID or when disabled", () => {
    apiClient.rag.useGetCollection({ collectionId: "" });
    expect(mockUseQuery.mock.calls.at(-1)![0].enabled).toBe(false);
    apiClient.rag.useGetCollection(
      { collectionId: "collection" },
      { enabled: false },
    );
    expect(mockUseQuery.mock.calls.at(-1)![0].enabled).toBe(false);
  });

  it("validates untyped Kendra source IDs without treating unknown data as zero sources", () => {
    const collection = {
      id: "collection",
      name: "Support",
      description: null,
      status: null,
    };
    expect(apiClient.collections.getSourceIds(collection)).toBeUndefined();
    expect(
      apiClient.collections.getSourceIds({
        ...collection,
        details: [{ id: 42 }],
      }),
    ).toBeUndefined();
    expect(
      apiClient.collections.getSourceIds({ ...collection, details: [] }),
    ).toEqual([]);
    expect(
      apiClient.collections.getSourceIds({
        ...collection,
        details: [{ id: "one" }],
      }),
    ).toEqual(["one"]);
  });

  it("searches directory users through the generated client with cancellation", async () => {
    const search = jest.mocked(usersApi.searchOktaUsersApiUsersSearchGet);
    const data = {
      users: [{ fullName: "Victoria Garcia", email: "victoria@okta.com" }],
    };
    search.mockResolvedValue({ data, status: 200, headers: new Headers() });
    const params = { q: "Victoria", limit: 20 };
    const signal = new AbortController().signal;
    await expect(apiClient.users.search(params, signal)).resolves.toEqual(data);
    expect(search).toHaveBeenCalledWith(params, { signal, cache: "no-store" });
  });

  it("keys directory queries by search parameters and forwards the query signal", async () => {
    const params = { q: "Victoria", limit: 20 };
    apiClient.users.useSearch(params, { enabled: true });
    const options = mockUseQuery.mock.calls.at(-1)![0];
    expect(options.queryKey).toEqual(["studio", "users", "search", params]);
    const signal = new AbortController().signal;
    await options.queryFn({ signal });
    expect(usersApi.searchOktaUsersApiUsersSearchGet).toHaveBeenLastCalledWith(
      params,
      { signal, cache: "no-store" },
    );
    apiClient.users.useSearch(params, { enabled: false });
    expect(mockUseQuery.mock.calls.at(-1)![0].enabled).toBe(false);
    apiClient.users.useSearch({ q: "  " });
    expect(mockUseQuery.mock.calls.at(-1)![0].enabled).toBe(false);
  });

  it("propagates directory failures instead of reporting an empty result", async () => {
    const error = new StudioApiError(
      503,
      "Unavailable",
      new Response(null, { status: 503 }),
    );
    jest
      .mocked(usersApi.searchOktaUsersApiUsersSearchGet)
      .mockRejectedValueOnce(error);
    await expect(apiClient.users.search({ q: "Vic" })).rejects.toBe(error);
  });
  it("checks names using the generated HEAD client with exclusion, cancellation and no cache", async () => {
    const check = jest.mocked(
      skillsApi.checkSkillNameExistsApiSkillsNameExistsHead,
    );
    check.mockResolvedValue({
      data: undefined,
      status: 200,
      headers: new Headers(),
    });
    const params = { skill_name: "Support", exclude_skill_id: "skill-1" };
    const signal = new AbortController().signal;
    await expect(apiClient.skills.nameExists(params, signal)).resolves.toBe(
      true,
    );
    expect(check).toHaveBeenCalledWith(params, { signal, cache: "no-store" });
  });

  it("treats only a HEAD 404 as an available name", async () => {
    const check = jest.mocked(
      skillsApi.checkSkillNameExistsApiSkillsNameExistsHead,
    );
    check.mockRejectedValue(
      new StudioApiError(404, "Not Found", new Response(null, { status: 404 })),
    );
    await expect(
      apiClient.skills.nameExists({ skill_name: "Support" }),
    ).resolves.toBe(false);
    for (const status of [401, 403, 422, 500]) {
      const error = new StudioApiError(
        status,
        "Failed",
        new Response(null, { status }),
      );
      check.mockRejectedValue(error);
      await expect(
        apiClient.skills.nameExists({ skill_name: "Support" }),
      ).rejects.toBe(error);
    }
    const error = new TypeError("Network failure");
    check.mockRejectedValue(error);
    await expect(
      apiClient.skills.nameExists({ skill_name: "Support" }),
    ).rejects.toBe(error);
  });

  it("updates one utterance through the generated client and unwraps its response", async () => {
    const request = jest.mocked(
      skillsApi.editSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdPatch,
    );
    const saved = {
      utterance_id: "utterance-1",
      utterance_text: "Updated question",
    };
    request.mockResolvedValue({
      data: saved,
      status: 200,
      headers: new Headers(),
    });
    await expect(
      apiClient.skills.updateUtterance({
        skillId: "skill-1",
        utteranceId: "utterance-1",
        body: { utterance_text: "Updated question" },
      }),
    ).resolves.toEqual(saved);
    expect(request).toHaveBeenCalledWith("skill-1", "utterance-1", {
      utterance_text: "Updated question",
    });
  });

  it("propagates single-utterance API failures to the caller", async () => {
    const error = new Error("Conflict");
    jest
      .mocked(
        skillsApi.editSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdPatch,
      )
      .mockRejectedValue(error);
    await expect(
      apiClient.skills.updateUtterance({
        skillId: "skill-1",
        utteranceId: "utterance-1",
        body: { utterance_text: "Updated question" },
      }),
    ).rejects.toBe(error);
  });
  it("deletes by ID through the generated client and unwraps the response", async () => {
    const deleted = {
      success: true,
      utterance_id: "utterance-1",
      utterance_text: "Reset my password",
    };
    const request = jest.mocked(
      skillsApi.deleteSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdDelete,
    );
    request.mockResolvedValue({
      data: deleted,
      status: 200,
      headers: new Headers(),
    });
    await expect(
      apiClient.skills.deleteUtterance({
        skillId: "skill-1",
        utteranceId: "utterance-1",
      }),
    ).resolves.toEqual(deleted);
    expect(request).toHaveBeenCalledWith("skill-1", "utterance-1");
  });

  it("bulk deletes through the generated client with one JSON request", async () => {
    const request = jest.mocked(
      skillsApi.bulkDeleteSkillUtterancesApiSkillsSkillIdUtterancesBulkDeletePost,
    );
    const body = {
      utterance_ids: Array.from(
        { length: 300 },
        (_, index) => `utterance-${index}`,
      ),
    };
    const deleted = {
      success: true,
      deleted_utterance_ids: body.utterance_ids,
    };
    request.mockResolvedValue({
      data: deleted,
      status: 200,
      headers: new Headers(),
    });
    await expect(
      apiClient.skills.bulkDeleteUtterances({ skillId: "skill-1", body }),
    ).resolves.toEqual(deleted);
    expect(request).toHaveBeenCalledTimes(1);
    expect(request).toHaveBeenCalledWith("skill-1", body);
  });

  it.each([403, 404, 409, 422, 500])(
    "propagates deletion errors (%i)",
    async (status) => {
      const error = new StudioApiError(
        status,
        "Deletion failed",
        new Response(null, { status }),
      );
      jest
        .mocked(
          skillsApi.deleteSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdDelete,
        )
        .mockRejectedValue(error);
      jest
        .mocked(
          skillsApi.bulkDeleteSkillUtterancesApiSkillsSkillIdUtterancesBulkDeletePost,
        )
        .mockRejectedValue(error);
      await expect(
        apiClient.skills.bulkDeleteUtterances({
          skillId: "skill-1",
          body: { utterance_ids: ["utterance-1", "utterance-2"] },
        }),
      ).rejects.toBe(error);
      await expect(
        apiClient.skills.deleteUtterance({
          skillId: "skill-1",
          utteranceId: "utterance-1",
        }),
      ).rejects.toBe(error);
    },
  );

  beforeEach(() => {
    jest.clearAllMocks();
    mockUseQuery.mockImplementation((options) => ({
      ...options,
      isLoading: false,
    }));
    mockUseMutation.mockImplementation(({ mutationFn, ...options }) => ({
      ...options,
      isPending: false,
      mutate: jest.fn(),
      mutateAsync: mutationFn,
    }));
  });

  it("list() calls the generated list request and unwraps data", async () => {
    mockGetAllSkills.mockResolvedValue({
      data: [{ id: "skill-1" }],
      status: 200,
      headers: new Headers(),
    });

    await expect(apiClient.skills.list()).resolves.toEqual([{ id: "skill-1" }]);
    expect(mockGetAllSkills).toHaveBeenCalledTimes(1);
  });

  it("listCategories() calls the generated categories request and unwraps data", async () => {
    mockGetSkillCategories.mockResolvedValue({
      data: [{ category_id: "category-1", category_name: "Support" }],
      status: 200,
      headers: new Headers(),
    });

    await expect(apiClient.skills.listCategories()).resolves.toEqual([
      { category_id: "category-1", category_name: "Support" },
    ]);
    expect(mockGetSkillCategories).toHaveBeenCalledTimes(1);
  });

  it("generateUtterances() returns utterances from the generated request", async () => {
    const body = {
      existing_utterances: ["Reset my password"],
      skill_description: "Helps with account access.",
      skill_name: "account-access",
    };
    mockGenerateUtterances.mockResolvedValue({
      data: { utterances: ["Unlock my account"] },
      status: 200,
      headers: new Headers(),
    });

    await expect(apiClient.skills.generateUtterances(body)).resolves.toEqual([
      "Unlock my account",
    ]);
    expect(mockGenerateUtterances).toHaveBeenCalledWith(body);
  });

  it("addTool() uses the generated endpoint and unwraps its response", async () => {
    const addTool = jest.mocked(
      skillsApi.addSkillToolApiSkillsSkillIdToolsPost,
    );
    addTool.mockResolvedValue({
      data: { ok: true },
      status: 201,
      headers: new Headers(),
    });
    await expect(
      apiClient.skills.addTool({
        skillId: "skill-1",
        body: { tool_id: "tool-1" },
      }),
    ).resolves.toEqual({ ok: true });
    expect(addTool).toHaveBeenCalledWith("skill-1", { tool_id: "tool-1" });
  });

  it("removeTool() uses the generated endpoint and propagates errors", async () => {
    const removeTool = jest.mocked(
      skillsApi.removeSkillToolApiSkillsSkillIdToolsToolIdDelete,
    );
    removeTool.mockResolvedValueOnce({
      data: { ok: true },
      status: 200,
      headers: new Headers(),
    });
    await expect(
      apiClient.skills.removeTool({ skillId: "skill-1", toolId: "tool-1" }),
    ).resolves.toEqual({ ok: true });
    expect(removeTool).toHaveBeenCalledWith("skill-1", "tool-1");
    removeTool.mockRejectedValueOnce(new Error("Access denied"));
    await expect(
      apiClient.skills.removeTool({ skillId: "skill-1", toolId: "tool-1" }),
    ).rejects.toThrow("Access denied");
  });

  it("checkCollisions() calls the generated collision request and unwraps data", async () => {
    const body = {
      skill_description: "Handles account recovery.",
      skill_id: "skill-1",
      skill_name: "Account recovery",
      utterances: ["Reset my password"],
    };
    const response = {
      description_checked: true,
      description_collisions: [],
      utterance_collisions: [
        {
          matched_skill_id: "skill-2",
          matched_skill_name: "Password help",
          matched_utterance_text: "I forgot my password",
          owners: [
            {
              email: "owner@okta.com",
              name: "Agent owner",
            },
          ],
          similarity: 0.91,
          utterance_text: "Reset my password",
        },
      ],
      utterances_checked: true,
    };
    mockCheckSkillCollisions.mockResolvedValue({
      data: response,
      status: 200,
      headers: new Headers(),
    });

    await expect(apiClient.skills.checkCollisions(body)).resolves.toEqual(
      response,
    );
    expect(mockCheckSkillCollisions).toHaveBeenCalledWith(body, {
      signal: undefined,
    });
    const controller = new AbortController();
    await apiClient.skills.checkCollisions(body, controller.signal);
    expect(mockCheckSkillCollisions).toHaveBeenLastCalledWith(body, {
      signal: controller.signal,
    });
  });

  it("useListCategories(options) forwards React Query options", () => {
    apiClient.skills.useListCategories({ staleTime: 60_000 } as never);

    expect(mockUseQuery).toHaveBeenCalledWith(
      expect.objectContaining({
        queryKey: ["studio", "skills", "categories", "list"],
        queryFn: apiClient.skills.listCategories,
        staleTime: 60_000,
      }),
    );
  });

  it("create() calls the generated create request and unwraps data", async () => {
    const body = {
      skill_name: "Expense approval",
      skill_description: "Helps with expenses",
      category_id: "category-1",
    };
    mockCreateSkill.mockResolvedValue({
      data: { id: "skill-1", ...body },
      status: 201,
      headers: new Headers(),
    });

    await expect(apiClient.skills.create(body)).resolves.toEqual({
      id: "skill-1",
      skill_name: "Expense approval",
      skill_description: "Helps with expenses",
      category_id: "category-1",
    });
    expect(mockCreateSkill).toHaveBeenCalledWith(body);
  });

  it("useList(options) forwards React Query options", () => {
    const onSuccess = jest.fn();

    apiClient.skills.useList({
      staleTime: 60_000,
      refetchOnWindowFocus: false,
      onSuccess,
    } as never);

    expect(mockUseQuery).toHaveBeenCalledWith(
      expect.objectContaining({
        queryKey: ["studio", "skills", "list"],
        queryFn: apiClient.skills.list,
        staleTime: 60_000,
        refetchOnWindowFocus: false,
        onSuccess,
      }),
    );
  });

  it("getPrompt() calls the generated prompt request and unwraps data", async () => {
    mockGetSkillPrompt.mockResolvedValue({
      data: { prompt: "Follow the support policy." },
      status: 200,
      headers: new Headers(),
    });

    await expect(
      apiClient.skills.getPrompt({ skillId: "skill-1" }),
    ).resolves.toEqual({ prompt: "Follow the support policy." });
    expect(mockGetSkillPrompt).toHaveBeenCalledWith("skill-1");
  });

  it("usePrompt(options) forwards React Query options", () => {
    apiClient.skills.usePrompt({ skillId: "skill-1" }, {
      staleTime: 60_000,
    } as never);

    expect(mockUseQuery).toHaveBeenCalledWith(
      expect.objectContaining({
        enabled: true,
        queryKey: ["studio", "skills", "prompt", "skill-1"],
        staleTime: 60_000,
      }),
    );
  });

  it("useCreate(options).create(params) hides mutate and mutateAsync", async () => {
    const onSuccess = jest.fn();
    const body = {
      skill_name: "Expense approval",
      skill_description: "Helps with expenses",
      category_id: "category-1",
    };
    mockCreateSkill.mockResolvedValue({
      data: { id: "skill-1", ...body },
      status: 201,
      headers: new Headers(),
    });

    const mutation = apiClient.skills.useCreate({ onSuccess } as never);

    expect("mutate" in mutation).toBe(false);
    expect("mutateAsync" in mutation).toBe(false);
    await expect(mutation.create(body)).resolves.toEqual({
      id: "skill-1",
      skill_name: "Expense approval",
      skill_description: "Helps with expenses",
      category_id: "category-1",
    });
    expect(mockUseMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        onSuccess,
        mutationFn: apiClient.skills.create,
      }),
    );
  });

  describe("eval", () => {
    it("listDatasets(params) calls the generated list request and unwraps data", async () => {
      mockListDatasets.mockResolvedValue({
        data: [{ id: "dataset-1" }],
        status: 200,
        headers: new Headers(),
      });

      await expect(apiClient.eval.listDatasets({ all: true })).resolves.toEqual(
        [{ id: "dataset-1" }],
      );
      expect(mockListDatasets).toHaveBeenCalledWith({ all: true });
    });

    it("validates upload metadata and forwards the abort signal to the generated operation", async () => {
      mockUploadDataset.mockResolvedValue({
        data: { dataset_id: "dataset-1", name: "Dataset", examples_created: 1 },
        status: 200,
        headers: new Headers(),
      });
      const body = { file: new Blob(["a"]), name: "Dataset" };
      const signal = new AbortController().signal;
      await expect(apiClient.eval.uploadDataset(body, signal)).resolves.toEqual(
        {
          id: "dataset-1",
          name: "Dataset",
          example_count: 1,
        },
      );
      expect(mockUploadDataset).toHaveBeenCalledWith(body, { signal });
    });

    it("updateDataset({datasetId, body}) calls the generated update request and unwraps data", async () => {
      mockUpdateDataset.mockResolvedValue({
        data: { id: "dataset-1" },
        status: 200,
        headers: new Headers(),
      });
      const body = { file: new Blob(["a"]), mode: "append" };

      await expect(
        apiClient.eval.updateDataset({ datasetId: "dataset-1", body }),
      ).resolves.toEqual({ id: "dataset-1" });
      expect(mockUpdateDataset).toHaveBeenCalledWith("dataset-1", body);
    });

    it("datasetExperiments({datasetId, params}) calls the generated request and unwraps data", async () => {
      mockDatasetExperiments.mockResolvedValue({
        data: [{ id: "session-1" }],
        status: 200,
        headers: new Headers(),
      });

      await expect(
        apiClient.eval.datasetExperiments({
          datasetId: "dataset-1",
          params: { limit: 50 },
        }),
      ).resolves.toEqual([{ id: "session-1" }]);
      expect(mockDatasetExperiments).toHaveBeenCalledWith("dataset-1", {
        limit: 50,
      });
    });

    it("results({sessionId}) calls the generated request and unwraps data", async () => {
      mockResults.mockResolvedValue({
        data: { total: 1 },
        status: 200,
        headers: new Headers(),
      });

      await expect(
        apiClient.eval.results({ sessionId: "session-1" }),
      ).resolves.toEqual({ total: 1 });
      expect(mockResults).toHaveBeenCalledWith("session-1", undefined);
    });

    it("detailedResults({sessionId}) calls the generated request and unwraps data", async () => {
      mockDetailedResults.mockResolvedValue({
        data: { runs: [] },
        status: 200,
        headers: new Headers(),
      });

      await expect(
        apiClient.eval.detailedResults({ sessionId: "session-1" }),
      ).resolves.toEqual({ runs: [] });
      expect(mockDetailedResults).toHaveBeenCalledWith("session-1", undefined);
    });

    it("runRouting(body) calls the generated request and unwraps data", async () => {
      mockRunRouting.mockResolvedValue({
        data: { eval_id: "eval-1" },
        status: 200,
        headers: new Headers(),
      });
      const body = { skill_ids: ["skill-1"], dataset_id: "dataset-1" };

      await expect(apiClient.eval.runRouting(body)).resolves.toEqual({
        eval_id: "eval-1",
      });
      expect(mockRunRouting).toHaveBeenCalledWith(body);
    });

    it("rerun uses the generated operation and validates the returned eval ID", async () => {
      const request =
        evalApi.evalRerunApiEvalExperimentsEvalIdRerunPost as jest.Mock;
      request.mockResolvedValue({
        data: { eval_id: "new-eval" },
        status: 200,
        headers: new Headers(),
      });
      await expect(apiClient.eval.rerun("original-eval")).resolves.toEqual({
        eval_id: "new-eval",
      });
      expect(request).toHaveBeenCalledWith("original-eval");
      request.mockResolvedValue({
        data: {},
        status: 200,
        headers: new Headers(),
      });
      await expect(apiClient.eval.rerun("original-eval")).rejects.toThrow();
    });

    it("status({evalId}) calls the generated request and unwraps data", async () => {
      mockStatus.mockResolvedValue({
        data: { status: "running" },
        status: 200,
        headers: new Headers(),
      });

      await expect(
        apiClient.eval.status({ evalId: "eval-1" }),
      ).resolves.toEqual({ status: "running" });
      expect(mockStatus).toHaveBeenCalledWith("eval-1");
    });

    it("cancel({evalId}) calls the generated request and unwraps data", async () => {
      mockCancel.mockResolvedValue({
        data: { cancelled: true },
        status: 200,
        headers: new Headers(),
      });

      await expect(
        apiClient.eval.cancel({ evalId: "eval-1" }),
      ).resolves.toEqual({ cancelled: true });
      expect(mockCancel).toHaveBeenCalledWith("eval-1");
    });
  });
});
