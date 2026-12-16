"use client";

import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  type QueryKey,
  type UseMutationOptions,
  type UseMutationResult,
  type UseQueryOptions,
  type UseQueryResult,
} from "@tanstack/react-query";

import * as agentsApi from "@/lib/generated/studio/agents/agents";
import * as collectionsApi from "@/lib/generated/studio/collections/collections";
import * as dashboardApi from "@/lib/generated/studio/dashboard/dashboard";
import * as evalApi from "@/lib/generated/studio/eval/eval";
import * as ragApi from "@/lib/generated/studio/rag/rag";
import * as ragProxyApi from "@/lib/generated/studio/rag-proxy/rag-proxy";
import * as rbacApi from "@/lib/generated/studio/rbac/rbac";
import * as reviewerChatApi from "@/lib/generated/studio/reviewer-chat/reviewer-chat";
import * as skillsApi from "@/lib/generated/studio/skills/skills";
import * as toolsApi from "@/lib/generated/studio/tools/tools";
import * as usersApi from "@/lib/generated/studio/users/users";
import { StudioApiError, studioFetchRaw } from "./studioFetch";
import { fetchAllExperimentDetails } from "./experiment-details";
import { EVAL_STATUS, isLiveRunStatus } from "@/types/studio-status";
import {
  parseEvalDatasets,
  parseStartedEval,
  parseDatasetExperiments,
  parseUploadedDataset,
  type EvalDataset,
  parseDatasetQuestions,
  parseExpectedSkills,
  parseExperimentMetrics,
  parseEvalRunStatus,
  parseEvalCancellation,
} from "./eval-datasets";
import type { RagCollectionWire } from "@/types/rag";
import type { DocumentRow as DocumentRowWire } from "@/features/udp-rag/components/data-source-documents/types";
import type { SourceField } from "@/features/udp-rag/components/data-source-editor/types";

// How often the experiments list refreshes while a run is live, and when nothing is running.
const LIVE_EXPERIMENTS_REFRESH_MS = 5_000;
const IDLE_EXPERIMENTS_REFRESH_MS = 30_000;

export type RagConnectorWire = {
  id: string;
  source_type: string;
  name: string;
  ui_config: {
    icon?: string;
    fields?: SourceField[];
    validation?: { at_least_one?: string[]; message?: string };
    metadata?: Array<{
      key: string;
      label: string;
      value: string;
      description?: string;
    }>;
  } | null;
};

type GeneratedEnvelope<TData = unknown> = {
  data: TData;
  status: number;
  headers: Headers;
};

type SuccessEnvelopeData<TResponse> = TResponse extends {
  data: infer TData;
  status: infer TStatus;
}
  ? `${TStatus & (number | string)}` extends `2${string}`
    ? TData
    : never
  : never;

type AsyncEnvelopeData<TFn extends (...args: never[]) => Promise<unknown>> =
  SuccessEnvelopeData<Awaited<ReturnType<TFn>>>;

type QueryOptions<TData> = Omit<
  UseQueryOptions<TData, StudioApiError, TData, QueryKey>,
  "queryFn" | "queryKey"
> & {
  queryKey?: QueryKey;
};

type MutationOptions<TData, TVariables> = UseMutationOptions<
  TData,
  StudioApiError,
  TVariables
>;

type NamedMutationResult<TName extends string, TData, TVariables> = Omit<
  UseMutationResult<TData, StudioApiError, TVariables>,
  "mutate" | "mutateAsync"
> &
  Record<TName, (variables: TVariables) => Promise<TData>>;

function unwrap<TResponse extends GeneratedEnvelope>(
  response: TResponse,
): SuccessEnvelopeData<TResponse> {
  return response.data as SuccessEnvelopeData<TResponse>;
}

function getGeneratedUtterances(response: unknown): string[] {
  if (
    typeof response === "object" &&
    response !== null &&
    "utterances" in response &&
    Array.isArray(response.utterances) &&
    response.utterances.every((utterance) => typeof utterance === "string")
  ) {
    return response.utterances;
  }

  throw new Error("The generated utterances response was invalid.");
}

function useStudioQuery<TData>(
  queryKey: QueryKey,
  queryFn: () => Promise<TData>,
  options?: QueryOptions<TData>,
): UseQueryResult<TData, StudioApiError> {
  return useQuery<TData, StudioApiError>({
    ...options,
    queryKey: options?.queryKey ?? queryKey,
    queryFn,
  });
}

function useNamedMutation<TName extends string, TData, TVariables>(
  actionName: TName,
  mutationFn: (variables: TVariables) => Promise<TData>,
  options?: MutationOptions<TData, TVariables>,
): NamedMutationResult<TName, TData, TVariables> {
  const mutation = useMutation<TData, StudioApiError, TVariables>({
    ...options,
    mutationFn,
  });
  const mutationState = { ...mutation } as Partial<typeof mutation>;
  const action = mutation.mutateAsync;
  delete mutationState.mutate;
  delete mutationState.mutateAsync;

  return {
    ...mutationState,
    [actionName]: action,
  } as NamedMutationResult<TName, TData, TVariables>;
}

export class SkillsClient {
  nameExists = async (
    params: Parameters<
      typeof skillsApi.checkSkillNameExistsApiSkillsNameExistsHead
    >[0],
    signal?: AbortSignal,
  ): Promise<boolean> => {
    try {
      await skillsApi.checkSkillNameExistsApiSkillsNameExistsHead(params, {
        signal,
        cache: "no-store",
      });
      return true;
    } catch (error) {
      if (error instanceof StudioApiError && error.status === 404) return false;
      throw error;
    }
  };

  list = async (): Promise<
    AsyncEnvelopeData<typeof skillsApi.getAllSkillsApiSkillsGet>
  > => unwrap(await skillsApi.getAllSkillsApiSkillsGet());

  useList(options?: QueryOptions<Awaited<ReturnType<typeof this.list>>>) {
    return useStudioQuery(["studio", "skills", "list"], this.list, options);
  }

  listCategories = async (): Promise<
    AsyncEnvelopeData<typeof skillsApi.getSkillCategoriesApiSkillsCategoriesGet>
  > => unwrap(await skillsApi.getSkillCategoriesApiSkillsCategoriesGet());

  useListCategories(
    options?: QueryOptions<Awaited<ReturnType<typeof this.listCategories>>>,
  ) {
    return useStudioQuery(
      ["studio", "skills", "categories", "list"],
      this.listCategories,
      options,
    );
  }

  // Skill change history (BTGAI-3870). The server restricts it to Super Admins.
  auditLog = async (
    params?: Parameters<
      typeof skillsApi.listSkillAuditLogApiSkillsAuditLogGet
    >[0],
    signal?: AbortSignal,
  ): Promise<
    AsyncEnvelopeData<typeof skillsApi.listSkillAuditLogApiSkillsAuditLogGet>
  > =>
    unwrap(
      await skillsApi.listSkillAuditLogApiSkillsAuditLogGet(params, {
        signal,
        cache: "no-store",
      }),
    );

  // Pages are chained by `next_cursor` (older rows), so `fetchNextPage` loads the next page.
  useAuditLog(
    params?: Omit<NonNullable<Parameters<typeof this.auditLog>[0]>, "before">,
  ) {
    return useInfiniteQuery({
      queryKey: ["studio", "skills", "audit-log", params ?? {}],
      queryFn: ({ pageParam, signal }) =>
        this.auditLog({ ...params, before: pageParam }, signal),
      initialPageParam: undefined as number | undefined,
      getNextPageParam: (page) => page.next_cursor ?? undefined,
    });
  }

  generateUtterances = async (
    body: Parameters<
      typeof skillsApi.generateUtterancesApiSkillsGenerateUtterancesPost
    >[0],
  ): Promise<string[]> =>
    getGeneratedUtterances(
      unwrap(
        await skillsApi.generateUtterancesApiSkillsGenerateUtterancesPost(body),
      ),
    );

  checkCollisions = async (
    body: Parameters<
      typeof skillsApi.checkSkillCollisionsApiSkillsCheckCollisionsPost
    >[0],
    signal?: AbortSignal,
  ): Promise<
    AsyncEnvelopeData<
      typeof skillsApi.checkSkillCollisionsApiSkillsCheckCollisionsPost
    >
  > =>
    unwrap(
      await skillsApi.checkSkillCollisionsApiSkillsCheckCollisionsPost(body, {
        signal,
      }),
    );

  useGenerateUtterances(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.generateUtterances>>,
      Parameters<typeof this.generateUtterances>[0]
    >,
  ) {
    return useNamedMutation(
      "generateUtterances",
      this.generateUtterances,
      options,
    );
  }

  get = async ({
    skillId,
  }: {
    skillId: string;
  }): Promise<
    AsyncEnvelopeData<typeof skillsApi.getSkillByIdApiSkillsSkillIdGet>
  > => unwrap(await skillsApi.getSkillByIdApiSkillsSkillIdGet(skillId));

  useGet(
    params: { skillId: string },
    options?: QueryOptions<Awaited<ReturnType<typeof this.get>>>,
  ) {
    return useStudioQuery(
      ["studio", "skills", "get", params.skillId],
      () => this.get(params),
      { enabled: Boolean(params.skillId), ...options },
    );
  }

  getPrompt = async ({
    skillId,
  }: {
    skillId: string;
  }): Promise<
    AsyncEnvelopeData<typeof skillsApi.getSkillPromptApiSkillsSkillIdPromptGet>
  > => unwrap(await skillsApi.getSkillPromptApiSkillsSkillIdPromptGet(skillId));

  usePrompt(
    params: { skillId: string },
    options?: QueryOptions<Awaited<ReturnType<typeof this.getPrompt>>>,
  ) {
    return useStudioQuery(
      ["studio", "skills", "prompt", params.skillId],
      () => this.getPrompt(params),
      { enabled: Boolean(params.skillId), ...options },
    );
  }

  create = async (
    body: Parameters<typeof skillsApi.createSkillApiSkillsPost>[0],
  ): Promise<AsyncEnvelopeData<typeof skillsApi.createSkillApiSkillsPost>> =>
    unwrap(await skillsApi.createSkillApiSkillsPost(body));

  useCreate(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.create>>,
      Parameters<typeof this.create>[0]
    >,
  ) {
    return useNamedMutation("create", this.create, options);
  }

  update = async ({
    skillId,
    body,
  }: {
    skillId: string;
    body: Parameters<typeof skillsApi.updateSkillApiSkillsSkillIdPut>[1];
  }): Promise<
    AsyncEnvelopeData<typeof skillsApi.updateSkillApiSkillsSkillIdPut>
  > => unwrap(await skillsApi.updateSkillApiSkillsSkillIdPut(skillId, body));

  useUpdate(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.update>>,
      Parameters<typeof this.update>[0]
    >,
  ) {
    return useNamedMutation("update", this.update, options);
  }

  addTool = async ({
    skillId,
    body,
  }: {
    skillId: string;
    body: Parameters<typeof skillsApi.addSkillToolApiSkillsSkillIdToolsPost>[1];
  }) =>
    unwrap(
      await skillsApi.addSkillToolApiSkillsSkillIdToolsPost(skillId, body),
    );

  removeTool = async ({
    skillId,
    toolId,
  }: {
    skillId: string;
    toolId: string;
  }) =>
    unwrap(
      await skillsApi.removeSkillToolApiSkillsSkillIdToolsToolIdDelete(
        skillId,
        toolId,
      ),
    );

  updateUtterance = async ({
    skillId,
    utteranceId,
    body,
  }: {
    skillId: string;
    utteranceId: string;
    body: Parameters<
      typeof skillsApi.editSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdPatch
    >[2];
  }): Promise<
    AsyncEnvelopeData<
      typeof skillsApi.editSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdPatch
    >
  > =>
    unwrap(
      await skillsApi.editSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdPatch(
        skillId,
        utteranceId,
        body,
      ),
    );

  deleteUtterance = async ({
    skillId,
    utteranceId,
  }: {
    skillId: string;
    utteranceId: string;
  }): Promise<
    AsyncEnvelopeData<
      typeof skillsApi.deleteSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdDelete
    >
  > =>
    unwrap(
      await skillsApi.deleteSkillUtteranceApiSkillsSkillIdUtterancesUtteranceIdDelete(
        skillId,
        utteranceId,
      ),
    );

  bulkDeleteUtterances = async ({
    skillId,
    body,
  }: {
    skillId: string;
    body: Parameters<
      typeof skillsApi.bulkDeleteSkillUtterancesApiSkillsSkillIdUtterancesBulkDeletePost
    >[1];
  }): Promise<
    AsyncEnvelopeData<
      typeof skillsApi.bulkDeleteSkillUtterancesApiSkillsSkillIdUtterancesBulkDeletePost
    >
  > =>
    unwrap(
      await skillsApi.bulkDeleteSkillUtterancesApiSkillsSkillIdUtterancesBulkDeletePost(
        skillId,
        body,
      ),
    );

  delete = async ({
    skillId,
  }: {
    skillId: string;
  }): Promise<
    AsyncEnvelopeData<typeof skillsApi.deleteSkillApiSkillsSkillIdDelete>
  > => unwrap(await skillsApi.deleteSkillApiSkillsSkillIdDelete(skillId));

  useDelete(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.delete>>,
      Parameters<typeof this.delete>[0]
    >,
  ) {
    return useNamedMutation("delete", this.delete, options);
  }

  /**
   * Clone `skillId` into a new draft linked back to it via `source_skill_id`.
   *
   * `body` defaults to `{}`: the server generates "<name>-clone" and the user
   * renames afterwards in the edit form, so callers do not pick a name up front.
   */
  clone = async ({
    skillId,
    body = {},
  }: {
    skillId: string;
    body?: Parameters<typeof skillsApi.cloneSkillApiSkillsSkillIdClonePost>[1];
  }): Promise<
    AsyncEnvelopeData<typeof skillsApi.cloneSkillApiSkillsSkillIdClonePost>
  > =>
    unwrap(await skillsApi.cloneSkillApiSkillsSkillIdClonePost(skillId, body));

  useClone(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.clone>>,
      Parameters<typeof this.clone>[0]
    >,
  ) {
    return useNamedMutation("clone", this.clone, options);
  }

  // Super Admin lifecycle actions (BTGAI-3999). The server enforces the role.
  deactivate = async (skillId: string) =>
    unwrap(
      await skillsApi.deactivateSkillApiSkillsSkillIdDeactivatePost(skillId),
    );

  reactivate = async (skillId: string) =>
    unwrap(
      await skillsApi.reactivateSkillApiSkillsSkillIdReactivatePost(skillId),
    );

  activate = async (skillId: string) =>
    unwrap(await skillsApi.activateSkillApiSkillsSkillIdActivatePost(skillId));

  makeDraft = async (skillId: string) =>
    unwrap(
      await skillsApi.makeSkillDraftApiSkillsSkillIdMakeDraftPost(skillId),
    );

  markFailed = async (skillId: string) =>
    unwrap(
      await skillsApi.markSkillFailedApiSkillsSkillIdMarkFailedPost(skillId),
    );

  useMarkFailed(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.markFailed>>,
      Parameters<typeof this.markFailed>[0]
    >,
  ) {
    return useNamedMutation("markFailed", this.markFailed, options);
  }

  useDeactivate(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.deactivate>>,
      Parameters<typeof this.deactivate>[0]
    >,
  ) {
    return useNamedMutation("deactivate", this.deactivate, options);
  }

  useReactivate(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.reactivate>>,
      Parameters<typeof this.reactivate>[0]
    >,
  ) {
    return useNamedMutation("reactivate", this.reactivate, options);
  }

  useActivate(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.activate>>,
      Parameters<typeof this.activate>[0]
    >,
  ) {
    return useNamedMutation("activate", this.activate, options);
  }

  useMakeDraft(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.makeDraft>>,
      Parameters<typeof this.makeDraft>[0]
    >,
  ) {
    return useNamedMutation("makeDraft", this.makeDraft, options);
  }
}

export class ToolsClient {
  list = async (): Promise<
    AsyncEnvelopeData<typeof toolsApi.getAllToolsApiToolsGet>
  > => unwrap(await toolsApi.getAllToolsApiToolsGet());

  useList(options?: QueryOptions<Awaited<ReturnType<typeof this.list>>>) {
    return useStudioQuery(["studio", "tools", "list"], this.list, options);
  }

  healthcheck = async ({
    mcpUrl,
  }: {
    mcpUrl: string;
  }): Promise<
    AsyncEnvelopeData<typeof toolsApi.toolHealthcheckApiToolsHealthcheckGet>
  > =>
    unwrap(
      await toolsApi.toolHealthcheckApiToolsHealthcheckGet({ mcp_url: mcpUrl }),
    );

  useHealthcheck(
    params: { mcpUrl?: string | null },
    options?: QueryOptions<Awaited<ReturnType<typeof this.healthcheck>>>,
  ) {
    const mcpUrl = params.mcpUrl ?? "";

    return useStudioQuery(
      ["studio", "tools", "healthcheck", mcpUrl],
      () => this.healthcheck({ mcpUrl }),
      { enabled: Boolean(mcpUrl), ...options },
    );
  }

  create = async (
    body: Parameters<typeof toolsApi.createToolApiToolsPost>[0],
  ): Promise<AsyncEnvelopeData<typeof toolsApi.createToolApiToolsPost>> =>
    unwrap(await toolsApi.createToolApiToolsPost(body));

  useCreate(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.create>>,
      Parameters<typeof this.create>[0]
    >,
  ) {
    return useNamedMutation("create", this.create, options);
  }

  update = async ({
    toolId,
    body,
  }: {
    toolId: string;
    body: Parameters<typeof toolsApi.updateToolApiToolsToolIdPut>[1];
  }): Promise<AsyncEnvelopeData<typeof toolsApi.updateToolApiToolsToolIdPut>> =>
    unwrap(await toolsApi.updateToolApiToolsToolIdPut(toolId, body));

  useUpdate(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.update>>,
      Parameters<typeof this.update>[0]
    >,
  ) {
    return useNamedMutation("update", this.update, options);
  }

  delete = async ({
    toolId,
  }: {
    toolId: string;
  }): Promise<
    AsyncEnvelopeData<typeof toolsApi.deleteToolApiToolsToolIdDelete>
  > => unwrap(await toolsApi.deleteToolApiToolsToolIdDelete(toolId));

  useDelete(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.delete>>,
      Parameters<typeof this.delete>[0]
    >,
  ) {
    return useNamedMutation("delete", this.delete, options);
  }
}

export class CollectionsClient {
  getSourceIds(
    collection: Awaited<ReturnType<typeof this.list>>[number],
  ): string[] | undefined {
    const details = collection.details;
    if (!Array.isArray(details)) return undefined;
    const ids: string[] = [];
    for (const detail of details) {
      if (!detail || typeof detail.id !== "string" || !detail.id.trim())
        return undefined;
      ids.push(detail.id);
    }
    return ids;
  }

  list = async (): Promise<
    AsyncEnvelopeData<typeof collectionsApi.getCollectionsApiCollectionsGet>
  > => unwrap(await collectionsApi.getCollectionsApiCollectionsGet());

  useList(options?: QueryOptions<Awaited<ReturnType<typeof this.list>>>) {
    return useStudioQuery(
      ["studio", "collections", "list"],
      this.list,
      options,
    );
  }

  get = async ({
    collectionId,
  }: {
    collectionId: string;
  }): Promise<
    AsyncEnvelopeData<
      typeof collectionsApi.getCollectionByIdApiCollectionsCollectionIdGet
    >
  > =>
    unwrap(
      await collectionsApi.getCollectionByIdApiCollectionsCollectionIdGet(
        collectionId,
      ),
    );

  useGet(
    params: { collectionId: string },
    options?: QueryOptions<Awaited<ReturnType<typeof this.get>>>,
  ) {
    return useStudioQuery(
      ["studio", "collections", "get", params.collectionId],
      () => this.get(params),
      { enabled: Boolean(params.collectionId), ...options },
    );
  }

  create = async (
    body: Parameters<
      typeof collectionsApi.createCollectionApiCollectionsPost
    >[0],
  ): Promise<
    AsyncEnvelopeData<typeof collectionsApi.createCollectionApiCollectionsPost>
  > => unwrap(await collectionsApi.createCollectionApiCollectionsPost(body));

  useCreate(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.create>>,
      Parameters<typeof this.create>[0]
    >,
  ) {
    return useNamedMutation("create", this.create, options);
  }

  update = async ({
    collectionId,
    body,
  }: {
    collectionId: string;
    body: Parameters<
      typeof collectionsApi.updateCollectionApiCollectionsCollectionIdPatch
    >[1];
  }): Promise<
    AsyncEnvelopeData<
      typeof collectionsApi.updateCollectionApiCollectionsCollectionIdPatch
    >
  > =>
    unwrap(
      await collectionsApi.updateCollectionApiCollectionsCollectionIdPatch(
        collectionId,
        body,
      ),
    );

  useUpdate(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.update>>,
      Parameters<typeof this.update>[0]
    >,
  ) {
    return useNamedMutation("update", this.update, options);
  }

  delete = async ({
    collectionId,
  }: {
    collectionId: string;
  }): Promise<
    AsyncEnvelopeData<
      typeof collectionsApi.deleteCollectionApiCollectionsCollectionIdDelete
    >
  > =>
    unwrap(
      await collectionsApi.deleteCollectionApiCollectionsCollectionIdDelete(
        collectionId,
      ),
    );

  useDelete(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.delete>>,
      Parameters<typeof this.delete>[0]
    >,
  ) {
    return useNamedMutation("delete", this.delete, options);
  }
}

export class AgentsClient {
  convertEscalationRules = async (
    body: Parameters<
      typeof agentsApi.convertEscalationRulesFromDescriptionStreamApiExpertAgentsConvertEscalationRulesStreamPost
    >[0],
  ): Promise<
    AsyncEnvelopeData<
      typeof agentsApi.convertEscalationRulesFromDescriptionStreamApiExpertAgentsConvertEscalationRulesStreamPost
    >
  > =>
    unwrap(
      await agentsApi.convertEscalationRulesFromDescriptionStreamApiExpertAgentsConvertEscalationRulesStreamPost(
        body,
      ),
    );
}

export class RagClient {
  getCollection = async (
    {
      collectionId,
    }: {
      collectionId: Parameters<
        typeof ragApi.getCollectionApiRagCollectionsCollectionIdGet
      >[0];
    },
    signal?: AbortSignal,
  ): Promise<
    Required<Pick<RagCollectionWire, "id" | "name" | "data_source_ids">> &
      Pick<
        RagCollectionWire,
        "created_by" | "description" | "owners" | "status"
      >
  > => {
    const data = unwrap(
      await ragApi.getCollectionApiRagCollectionsCollectionIdGet(collectionId, {
        signal,
      }),
    );
    if (
      !data ||
      typeof data !== "object" ||
      !("id" in data) ||
      typeof data.id !== "string" ||
      data.id !== collectionId ||
      !("name" in data) ||
      typeof data.name !== "string" ||
      !data.name.trim() ||
      !("data_source_ids" in data) ||
      !Array.isArray(data.data_source_ids) ||
      !data.data_source_ids.every(
        (id): id is string => typeof id === "string" && Boolean(id.trim()),
      )
    )
      throw new Error("The collection response was invalid.");
    return {
      id: data.id,
      name: data.name,
      data_source_ids: data.data_source_ids,
      created_by:
        "created_by" in data && typeof data.created_by === "string"
          ? data.created_by
          : undefined,
      description:
        "description" in data && typeof data.description === "string"
          ? data.description
          : undefined,
      owners:
        "owners" in data && Array.isArray(data.owners)
          ? data.owners.filter(
              (owner): owner is string => typeof owner === "string",
            )
          : undefined,
      status:
        "status" in data && typeof data.status === "string"
          ? data.status
          : undefined,
    };
  };

  useGetCollection(
    params: Parameters<typeof this.getCollection>[0],
    options?: QueryOptions<Awaited<ReturnType<typeof this.getCollection>>>,
  ) {
    return useQuery<
      Awaited<ReturnType<typeof this.getCollection>>,
      StudioApiError
    >({
      ...options,
      enabled: Boolean(params.collectionId) && options?.enabled !== false,
      queryKey: ["studio", "rag", "collection", params.collectionId],
      queryFn: ({ signal }) => this.getCollection(params, signal),
    });
  }

  search = async (
    body: Parameters<typeof ragProxyApi.ragSearchApiRagSearchPost>[0],
  ): Promise<AsyncEnvelopeData<typeof ragProxyApi.ragSearchApiRagSearchPost>> =>
    unwrap(await ragProxyApi.ragSearchApiRagSearchPost(body));

  ask = async (
    body: Parameters<typeof ragProxyApi.ragAskApiRagAskPost>[0],
  ): Promise<AsyncEnvelopeData<typeof ragProxyApi.ragAskApiRagAskPost>> =>
    unwrap(await ragProxyApi.ragAskApiRagAskPost(body));

  createCollection = async (
    body: Parameters<typeof ragApi.createCollectionApiRagCollectionsPost>[0],
  ): Promise<
    AsyncEnvelopeData<typeof ragApi.createCollectionApiRagCollectionsPost>
  > => unwrap(await ragApi.createCollectionApiRagCollectionsPost(body));

  useCreateCollection(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.createCollection>>,
      Parameters<typeof this.createCollection>[0]
    >,
  ) {
    return useNamedMutation("createCollection", this.createCollection, options);
  }

  updateCollection = async ({
    collectionId,
    body,
  }: {
    collectionId: string;
    body: Parameters<
      typeof ragApi.updateCollectionApiRagCollectionsCollectionIdPatch
    >[1];
  }): Promise<
    AsyncEnvelopeData<
      typeof ragApi.updateCollectionApiRagCollectionsCollectionIdPatch
    >
  > =>
    unwrap(
      await ragApi.updateCollectionApiRagCollectionsCollectionIdPatch(
        collectionId,
        body,
      ),
    );

  useUpdateCollection(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.updateCollection>>,
      Parameters<typeof this.updateCollection>[0]
    >,
  ) {
    return useNamedMutation("updateCollection", this.updateCollection, options);
  }

  listDataSources = async (
    params?: Parameters<typeof ragApi.listDataSourcesApiRagDataSourcesGet>[0],
  ): Promise<
    AsyncEnvelopeData<typeof ragApi.listDataSourcesApiRagDataSourcesGet>
  > => unwrap(await ragApi.listDataSourcesApiRagDataSourcesGet(params));

  useListDataSources(
    params?: Parameters<typeof ragApi.listDataSourcesApiRagDataSourcesGet>[0],
    options?: QueryOptions<Awaited<ReturnType<typeof this.listDataSources>>>,
  ) {
    return useStudioQuery(
      ["studio", "rag", "dataSources", params],
      () => this.listDataSources(params),
      options,
    );
  }

  // The create response has no declared model in the OpenAPI spec, so the saved
  // data source id is checked here before callers rely on it.
  createDataSource = async (
    body: Parameters<typeof ragApi.createDataSourceApiRagDataSourcesPost>[0],
  ): Promise<{ id: string }> => {
    const data = unwrap(
      await ragApi.createDataSourceApiRagDataSourcesPost(body),
    );
    if (
      !data ||
      typeof data !== "object" ||
      typeof (data as { id?: unknown }).id !== "string"
    )
      throw new Error("The create data source response was invalid.");
    return data as { id: string };
  };

  useCreateDataSource(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.createDataSource>>,
      Parameters<typeof this.createDataSource>[0]
    >,
  ) {
    return useNamedMutation("createDataSource", this.createDataSource, options);
  }

  updateDataSource = async ({
    dsId,
    body,
  }: {
    dsId: string;
    body: Parameters<
      typeof ragApi.updateDataSourceApiRagDataSourcesDsIdPatch
    >[1];
  }): Promise<
    AsyncEnvelopeData<typeof ragApi.updateDataSourceApiRagDataSourcesDsIdPatch>
  > =>
    unwrap(await ragApi.updateDataSourceApiRagDataSourcesDsIdPatch(dsId, body));

  useUpdateDataSource(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.updateDataSource>>,
      Parameters<typeof this.updateDataSource>[0]
    >,
  ) {
    return useNamedMutation("updateDataSource", this.updateDataSource, options);
  }

  // The data source response has no declared model in the OpenAPI spec, so the
  // name is checked here before callers use it as a label.
  getDataSource = async (dsId: string): Promise<{ name?: string }> => {
    const data = unwrap(
      await ragApi.getDataSourceApiRagDataSourcesDsIdGet(dsId),
    );
    if (!data || typeof data !== "object")
      throw new Error("The data source response was invalid.");
    return data as { name?: string };
  };

  useGetDataSource(
    dsId: string,
    options?: QueryOptions<Awaited<ReturnType<typeof this.getDataSource>>>,
  ) {
    return useStudioQuery(
      ["studio", "rag", "dataSource", dsId],
      () => this.getDataSource(dsId),
      options,
    );
  }

  // The documents response has no declared fields in the OpenAPI spec, so the
  // page's two fields are checked here before callers read them.
  listDocumentsForDataSource = async (
    dsId: string,
    params?: Parameters<
      typeof ragApi.listDocumentsForDataSourceApiRagDataSourcesDsIdDocumentsGet
    >[1],
  ): Promise<{ items: DocumentRowWire[]; total: number }> => {
    const data = unwrap(
      await ragApi.listDocumentsForDataSourceApiRagDataSourcesDsIdDocumentsGet(
        dsId,
        params,
      ),
    ) as { items?: unknown; total?: unknown } | null;
    if (!data || !Array.isArray(data.items) || typeof data.total !== "number")
      throw new Error("The documents response was invalid.");
    return { items: data.items, total: data.total };
  };

  useListDocumentsForDataSource(
    dsId: string,
    params?: Parameters<
      typeof ragApi.listDocumentsForDataSourceApiRagDataSourcesDsIdDocumentsGet
    >[1],
    options?: QueryOptions<
      Awaited<ReturnType<typeof this.listDocumentsForDataSource>>
    >,
  ) {
    return useStudioQuery(
      ["studio", "rag", "dataSources", dsId, "documents", params],
      () => this.listDocumentsForDataSource(dsId, params),
      options,
    );
  }

  listConnectors = async (
    signal?: AbortSignal,
  ): Promise<RagConnectorWire[]> => {
    const data = unwrap(
      await ragApi.listConnectorsApiRagConnectorsGet(undefined, { signal }),
    );
    if (
      !Array.isArray(data) ||
      !data.every(
        (c) =>
          c &&
          typeof c === "object" &&
          typeof c.id === "string" &&
          typeof c.source_type === "string",
      )
    )
      throw new Error("The connectors response was invalid.");
    return data as RagConnectorWire[];
  };

  useListConnectors(options?: QueryOptions<RagConnectorWire[]>) {
    return useStudioQuery(
      ["studio", "rag", "connectors"],
      () => this.listConnectors(),
      options,
    );
  }

  transitionDataSource = async ({
    dsId,
    body,
  }: {
    dsId: string;
    body: Parameters<
      typeof ragApi.transitionDataSourceApiRagDataSourcesDsIdTransitionPost
    >[1];
  }): Promise<
    AsyncEnvelopeData<
      typeof ragApi.transitionDataSourceApiRagDataSourcesDsIdTransitionPost
    >
  > =>
    unwrap(
      await ragApi.transitionDataSourceApiRagDataSourcesDsIdTransitionPost(
        dsId,
        body,
      ),
    );

  useTransitionDataSource(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.transitionDataSource>>,
      Parameters<typeof this.transitionDataSource>[0]
    >,
  ) {
    return useNamedMutation(
      "transitionDataSource",
      this.transitionDataSource,
      options,
    );
  }

  transitionCollection = async ({
    collectionId,
    body,
  }: {
    collectionId: string;
    body: Parameters<
      typeof ragApi.transitionCollectionApiRagCollectionsCollectionIdTransitionPost
    >[1];
  }): Promise<
    AsyncEnvelopeData<
      typeof ragApi.transitionCollectionApiRagCollectionsCollectionIdTransitionPost
    >
  > =>
    unwrap(
      await ragApi.transitionCollectionApiRagCollectionsCollectionIdTransitionPost(
        collectionId,
        body,
      ),
    );

  useTransitionCollection(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.transitionCollection>>,
      Parameters<typeof this.transitionCollection>[0]
    >,
  ) {
    return useNamedMutation(
      "transitionCollection",
      this.transitionCollection,
      options,
    );
  }

  listCollections = async (
    params?: Parameters<typeof ragApi.listCollectionsApiRagCollectionsGet>[0],
  ): Promise<
    AsyncEnvelopeData<typeof ragApi.listCollectionsApiRagCollectionsGet>
  > => unwrap(await ragApi.listCollectionsApiRagCollectionsGet(params));

  useListCollections(
    params?: Parameters<typeof ragApi.listCollectionsApiRagCollectionsGet>[0],
    options?: QueryOptions<Awaited<ReturnType<typeof this.listCollections>>>,
  ) {
    return useStudioQuery(
      ["studio", "rag", "collections", params],
      () => this.listCollections(params),
      options,
    );
  }

  listConsumerBindings = async (
    params?: Parameters<
      typeof ragApi.listConsumerBindingsApiRagConsumerBindingsGet
    >[0],
  ): Promise<
    AsyncEnvelopeData<
      typeof ragApi.listConsumerBindingsApiRagConsumerBindingsGet
    >
  > =>
    unwrap(await ragApi.listConsumerBindingsApiRagConsumerBindingsGet(params));

  useListConsumerBindings(
    params?: Parameters<
      typeof ragApi.listConsumerBindingsApiRagConsumerBindingsGet
    >[0],
    options?: QueryOptions<
      Awaited<ReturnType<typeof this.listConsumerBindings>>
    >,
  ) {
    return useStudioQuery(
      ["studio", "rag", "consumerBindings", params],
      () => this.listConsumerBindings(params),
      options,
    );
  }
}

export class EvalClient {
  questions = async ({
    datasetId,
    params,
    signal,
  }: {
    datasetId: string;
    params?: Parameters<
      typeof evalApi.evalDatasetQuestionsApiEvalDatasetsDatasetIdQuestionsGet
    >[1];
    signal?: AbortSignal;
  }) =>
    parseDatasetQuestions(
      unwrap(
        await evalApi.evalDatasetQuestionsApiEvalDatasetsDatasetIdQuestionsGet(
          datasetId,
          params,
          { signal },
        ),
      ),
    );

  useQuestions(datasetId: string, offset: number, limit: number) {
    return useQuery({
      queryKey: ["studio", "eval", "questions", datasetId, offset, limit],
      queryFn: ({ signal }) =>
        this.questions({ datasetId, params: { offset, limit }, signal }),
    });
  }

  expectedSkills = async ({
    datasetId,
    signal,
  }: {
    datasetId: string;
    signal?: AbortSignal;
  }) =>
    parseExpectedSkills(
      unwrap(
        await evalApi.evalDatasetExpectedSkillsApiEvalDatasetsDatasetIdExpectedSkillsGet(
          datasetId,
          { signal },
        ),
      ),
    );

  // Disabled until a dataset is chosen. Not retried: a failure is shown as a notice and the user
  // can still pick agents by hand.
  useExpectedSkills(datasetId: string | undefined) {
    return useQuery({
      queryKey: ["studio", "eval", "expectedSkills", datasetId],
      queryFn: ({ signal }) =>
        this.expectedSkills({ datasetId: datasetId!, signal }),
      enabled: Boolean(datasetId),
      retry: false,
    });
  }

  useExperimentMetrics(sessionId: string, isRunning = false) {
    return useQuery({
      queryKey: ["studio", "eval", "metrics", sessionId],
      queryFn: async ({ signal }) =>
        parseExperimentMetrics(
          unwrap(
            await evalApi.evalExperimentResultsApiEvalExperimentsSessionIdResultsGet(
              sessionId,
              undefined,
              { signal },
            ),
          ),
        ),
      staleTime: 30_000,
      refetchInterval: isRunning ? 5_000 : false,
    });
  }

  useExperimentDetails(sessionId: string, isRunning = false) {
    return useQuery({
      queryKey: ["studio", "eval", "detailed-results", sessionId],
      queryFn: ({ signal }) => fetchAllExperimentDetails(sessionId, signal),
      refetchInterval: isRunning ? 5_000 : false,
      staleTime: 30_000,
    });
  }

  useExperimentMetadata(sessionId: string, datasetId?: string) {
    return useQuery({
      queryKey: ["studio", "eval", "session-metadata", datasetId, sessionId],
      enabled: Boolean(datasetId),
      queryFn: async ({ signal }) => {
        for (let offset = 0; ; offset += 20) {
          const rows = parseDatasetExperiments(
            unwrap(
              await evalApi.evalDatasetExperimentsApiEvalDatasetsDatasetIdExperimentsGet(
                datasetId!,
                { offset, limit: 20 },
                { signal },
              ),
            ),
          );
          const session = rows.find((row) => row.id === sessionId);
          if (session) return session;
          if (rows.length < 20) return null;
        }
      },
      refetchInterval: (query) =>
        query.state.data?.status === EVAL_STATUS.running &&
        !query.state.data.eval_id
          ? 5_000
          : false,
      staleTime: 30_000,
    });
  }

  runStatus = async (evalId: string, signal?: AbortSignal) =>
    parseEvalRunStatus(
      unwrap(
        await evalApi.evalStatusApiEvalStatusEvalIdGet(evalId, { signal }),
      ),
    );

  useExperimentConfiguration(evalId?: string, enabled = true) {
    return useQuery({
      queryKey: ["studio", "eval", "configuration", evalId],
      queryFn: ({ signal }) => this.runStatus(evalId!, signal),
      enabled: Boolean(evalId) && enabled,
      staleTime: Infinity,
    });
  }

  useRunStatus(evalId: string, enabled = true, expectedSessionId?: string) {
    return useQuery({
      queryKey: ["studio", "eval", "status", evalId],
      enabled: Boolean(evalId) && enabled,
      queryFn: ({ signal }) => this.runStatus(evalId, signal),
      refetchInterval: (query) =>
        expectedSessionId &&
        query.state.data?.experiment_id &&
        query.state.data.experiment_id !== expectedSessionId
          ? false
          : !query.state.data ||
              ![
                EVAL_STATUS.completed,
                EVAL_STATUS.error,
                EVAL_STATUS.cancelled,
                "failed",
                "done",
              ].includes(query.state.data.status)
            ? 5_000
            : false,
    });
  }

  cancelRun = async (evalId: string) =>
    parseEvalCancellation(await this.cancel({ evalId }));

  useDatasetExperiments(
    datasetId: string,
    offset: number,
    limit: number,
    options?: { isRunLive?: boolean },
  ) {
    return useQuery({
      queryKey: ["studio", "eval", "experiments", datasetId, offset, limit],
      queryFn: ({ signal }) =>
        this.fetchDatasetExperiments(datasetId, offset, limit, signal),
      // Fast while a run is live. The list holds LangSmith sessions, and a queued run has none
      // until a worker starts it, so the caller's own view of the run (isRunLive) counts too.
      // Otherwise still slow-polled, so a run another user starts on this dataset shows up
      // without a reload (BTGAI-3771).
      refetchInterval: (query) =>
        options?.isRunLive ||
        query.state.data?.some((row) => isLiveRunStatus(row.status))
          ? LIVE_EXPERIMENTS_REFRESH_MS
          : IDLE_EXPERIMENTS_REFRESH_MS,
    });
  }

  fetchDatasetExperiments = async (
    datasetId: string,
    offset: number,
    limit: number,
    signal?: AbortSignal,
  ) =>
    parseDatasetExperiments(
      unwrap(
        await evalApi.evalDatasetExperimentsApiEvalDatasetsDatasetIdExperimentsGet(
          datasetId,
          { offset, limit },
          { signal },
        ),
      ),
    );
  listDatasets = async (
    params?: Parameters<typeof evalApi.evalListDatasetsApiEvalDatasetsGet>[0],
  ): Promise<EvalDataset[]> =>
    parseEvalDatasets(
      unwrap(await evalApi.evalListDatasetsApiEvalDatasetsGet(params)),
    );

  useListDatasets(
    params?: Parameters<typeof evalApi.evalListDatasetsApiEvalDatasetsGet>[0],
    options?: QueryOptions<Awaited<ReturnType<typeof this.listDatasets>>>,
  ) {
    return useStudioQuery(
      ["studio", "eval", "datasets", params],
      () => this.listDatasets(params),
      options,
    );
  }

  uploadDataset = async (
    body: Parameters<
      typeof evalApi.evalUploadDatasetApiEvalDatasetsUploadPost
    >[0],
    signal?: AbortSignal,
  ) =>
    parseUploadedDataset(
      unwrap(
        await evalApi.evalUploadDatasetApiEvalDatasetsUploadPost(body, {
          signal,
        }),
      ),
    );

  updateDataset = async ({
    datasetId,
    body,
  }: {
    datasetId: string;
    body: Parameters<
      typeof evalApi.evalUpdateDatasetApiEvalDatasetsDatasetIdExamplesPut
    >[1];
  }): Promise<
    AsyncEnvelopeData<
      typeof evalApi.evalUpdateDatasetApiEvalDatasetsDatasetIdExamplesPut
    >
  > =>
    unwrap(
      await evalApi.evalUpdateDatasetApiEvalDatasetsDatasetIdExamplesPut(
        datasetId,
        body,
      ),
    );

  datasetExperiments = async ({
    datasetId,
    params,
  }: {
    datasetId: string;
    params?: Parameters<
      typeof evalApi.evalDatasetExperimentsApiEvalDatasetsDatasetIdExperimentsGet
    >[1];
  }): Promise<
    AsyncEnvelopeData<
      typeof evalApi.evalDatasetExperimentsApiEvalDatasetsDatasetIdExperimentsGet
    >
  > =>
    unwrap(
      await evalApi.evalDatasetExperimentsApiEvalDatasetsDatasetIdExperimentsGet(
        datasetId,
        params,
      ),
    );

  results = async ({
    sessionId,
    params,
  }: {
    sessionId: string;
    params?: Parameters<
      typeof evalApi.evalExperimentResultsApiEvalExperimentsSessionIdResultsGet
    >[1];
  }): Promise<
    AsyncEnvelopeData<
      typeof evalApi.evalExperimentResultsApiEvalExperimentsSessionIdResultsGet
    >
  > =>
    unwrap(
      await evalApi.evalExperimentResultsApiEvalExperimentsSessionIdResultsGet(
        sessionId,
        params,
      ),
    );

  detailedResults = async ({
    sessionId,
    params,
  }: {
    sessionId: string;
    params?: Parameters<
      typeof evalApi.evalExperimentDetailedResultsApiEvalExperimentsSessionIdDetailedResultsGet
    >[1];
  }): Promise<
    AsyncEnvelopeData<
      typeof evalApi.evalExperimentDetailedResultsApiEvalExperimentsSessionIdDetailedResultsGet
    >
  > =>
    unwrap(
      await evalApi.evalExperimentDetailedResultsApiEvalExperimentsSessionIdDetailedResultsGet(
        sessionId,
        params,
      ),
    );

  runRouting = async (
    body: Parameters<typeof evalApi.evalRunRoutingApiEvalRunRoutingPost>[0] & {
      // Forward-compatible until the generated contract includes description.
      description?: string;
    },
  ) =>
    parseStartedEval(
      unwrap(await evalApi.evalRunRoutingApiEvalRunRoutingPost(body)),
    );

  rerun = async (evalId: string) =>
    parseStartedEval(
      unwrap(await evalApi.evalRerunApiEvalExperimentsEvalIdRerunPost(evalId)),
    );

  status = async ({
    evalId,
  }: {
    evalId: string;
  }): Promise<
    AsyncEnvelopeData<typeof evalApi.evalStatusApiEvalStatusEvalIdGet>
  > => unwrap(await evalApi.evalStatusApiEvalStatusEvalIdGet(evalId));

  cancel = async ({
    evalId,
  }: {
    evalId: string;
  }): Promise<
    AsyncEnvelopeData<typeof evalApi.evalCancelApiEvalCancelEvalIdPost>
  > => unwrap(await evalApi.evalCancelApiEvalCancelEvalIdPost(evalId));

  submitFeedback = async (
    body: Parameters<typeof evalApi.submitFeedbackApiEvalFeedbackPost>[0],
  ): Promise<
    AsyncEnvelopeData<typeof evalApi.submitFeedbackApiEvalFeedbackPost>
  > => unwrap(await evalApi.submitFeedbackApiEvalFeedbackPost(body));

  useSubmitFeedback(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.submitFeedback>>,
      Parameters<typeof this.submitFeedback>[0]
    >,
  ) {
    return useNamedMutation("submitFeedback", this.submitFeedback, options);
  }
}

export class RbacClient {
  access = async (): Promise<
    AsyncEnvelopeData<typeof rbacApi.getAccessApiRbacAccessGet>
  > => unwrap(await rbacApi.getAccessApiRbacAccessGet());

  useAccess(options?: QueryOptions<Awaited<ReturnType<typeof this.access>>>) {
    return useStudioQuery(["studio", "rbac", "access"], this.access, options);
  }

  users = async (
    params?: Parameters<typeof rbacApi.getUsersApiRbacUsersGet>[0],
  ): Promise<AsyncEnvelopeData<typeof rbacApi.getUsersApiRbacUsersGet>> =>
    unwrap(await rbacApi.getUsersApiRbacUsersGet(params));

  useUsers(
    params?: Parameters<typeof this.users>[0],
    options?: QueryOptions<Awaited<ReturnType<typeof this.users>>>,
  ) {
    return useStudioQuery(
      ["studio", "rbac", "users", params],
      () => this.users(params),
      options,
    );
  }

  reviewers = async (): Promise<
    AsyncEnvelopeData<typeof rbacApi.getReviewersApiRbacReviewersGet>
  > => unwrap(await rbacApi.getReviewersApiRbacReviewersGet());

  useReviewers(
    options?: QueryOptions<Awaited<ReturnType<typeof this.reviewers>>>,
  ) {
    return useStudioQuery(
      ["studio", "rbac", "reviewers"],
      this.reviewers,
      options,
    );
  }

  addReviewer = async (
    body: Parameters<typeof rbacApi.postReviewerApiRbacReviewersPost>[0],
  ): Promise<
    AsyncEnvelopeData<typeof rbacApi.postReviewerApiRbacReviewersPost>
  > => unwrap(await rbacApi.postReviewerApiRbacReviewersPost(body));

  useAddReviewer(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.addReviewer>>,
      Parameters<typeof this.addReviewer>[0]
    >,
  ) {
    return useNamedMutation("addReviewer", this.addReviewer, options);
  }

  updateReviewers = async (
    body: Parameters<typeof rbacApi.updateReviewersApiRbacReviewersPatch>[0],
  ): Promise<
    AsyncEnvelopeData<typeof rbacApi.updateReviewersApiRbacReviewersPatch>
  > => unwrap(await rbacApi.updateReviewersApiRbacReviewersPatch(body));

  useUpdateReviewers(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.updateReviewers>>,
      Parameters<typeof this.updateReviewers>[0]
    >,
  ) {
    return useNamedMutation("updateReviewers", this.updateReviewers, options);
  }

  batchRemoveReviewers = async (
    body: Parameters<typeof rbacApi.deleteReviewersApiRbacReviewersDelete>[0],
  ): Promise<
    AsyncEnvelopeData<typeof rbacApi.deleteReviewersApiRbacReviewersDelete>
  > => unwrap(await rbacApi.deleteReviewersApiRbacReviewersDelete(body));

  useBatchRemoveReviewers(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.batchRemoveReviewers>>,
      Parameters<typeof this.batchRemoveReviewers>[0]
    >,
  ) {
    return useNamedMutation(
      "batchRemoveReviewers",
      this.batchRemoveReviewers,
      options,
    );
  }

  removeReviewer = async (userId: string): Promise<void> => {
    await unwrap(
      await rbacApi.deleteReviewerApiRbacReviewersUserIdDelete(userId),
    );
  };

  useRemoveReviewer(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.removeReviewer>>,
      Parameters<typeof this.removeReviewer>[0]
    >,
  ) {
    return useNamedMutation("removeReviewer", this.removeReviewer, options);
  }

  assumeRole = async (
    body: Parameters<
      typeof rbacApi.postRoleAssumptionApiRbacRoleAssumptionPost
    >[0],
  ): Promise<
    AsyncEnvelopeData<
      typeof rbacApi.postRoleAssumptionApiRbacRoleAssumptionPost
    >
  > => unwrap(await rbacApi.postRoleAssumptionApiRbacRoleAssumptionPost(body));

  revertRole = async (): Promise<void> => {
    await unwrap(
      await rbacApi.deleteRoleAssumptionApiRbacRoleAssumptionDelete(),
    );
  };

  // Super Admin access management (BTGAI-3999). The server enforces the role.
  superAdmins = async (): Promise<
    AsyncEnvelopeData<typeof rbacApi.getSuperAdminsApiRbacSuperAdminsGet>
  > => unwrap(await rbacApi.getSuperAdminsApiRbacSuperAdminsGet());

  useSuperAdmins(
    options?: QueryOptions<Awaited<ReturnType<typeof this.superAdmins>>>,
  ) {
    return useStudioQuery(
      ["studio", "rbac", "super-admins"],
      this.superAdmins,
      options,
    );
  }

  grantSuperAdmin = async (email: string) =>
    unwrap(await rbacApi.postSuperAdminApiRbacSuperAdminsPost({ email }));

  revokeSuperAdmin = async (userId: string) =>
    unwrap(
      await rbacApi.deleteSuperAdminApiRbacSuperAdminsUserIdDelete(userId),
    );

  useGrantSuperAdmin(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.grantSuperAdmin>>,
      string
    >,
  ) {
    return useNamedMutation("grantSuperAdmin", this.grantSuperAdmin, options);
  }

  useRevokeSuperAdmin(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.revokeSuperAdmin>>,
      string
    >,
  ) {
    return useNamedMutation("revokeSuperAdmin", this.revokeSuperAdmin, options);
  }

  skillOwners = async (
    skillId: string,
  ): Promise<
    AsyncEnvelopeData<
      typeof rbacApi.getEntityOwnersApiRbacEntitiesEntityTypeEntityIdOwnersGet
    >
  > =>
    unwrap(
      await rbacApi.getEntityOwnersApiRbacEntitiesEntityTypeEntityIdOwnersGet(
        "skill",
        skillId,
      ),
    );

  useSkillOwners(
    skillId: string,
    options?: QueryOptions<Awaited<ReturnType<typeof this.skillOwners>>>,
  ) {
    return useStudioQuery(
      ["studio", "rbac", "owners", "skill", skillId],
      () => this.skillOwners(skillId),
      { enabled: Boolean(skillId), ...options },
    );
  }

  addSkillOwner = async ({
    email,
    skillId,
  }: {
    email: string;
    skillId: string;
  }) =>
    unwrap(
      await rbacApi.postEntityOwnerApiRbacEntitiesEntityTypeEntityIdOwnersPost(
        "skill",
        skillId,
        { email },
      ),
    );

  removeSkillOwner = async ({
    skillId,
    userId,
  }: {
    skillId: string;
    userId: string;
  }) =>
    unwrap(
      await rbacApi.deleteEntityOwnerApiRbacEntitiesEntityTypeEntityIdOwnersUserIdDelete(
        "skill",
        skillId,
        userId,
      ),
    );

  useAddSkillOwner(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.addSkillOwner>>,
      Parameters<typeof this.addSkillOwner>[0]
    >,
  ) {
    return useNamedMutation("addSkillOwner", this.addSkillOwner, options);
  }

  useRemoveSkillOwner(
    options?: MutationOptions<
      Awaited<ReturnType<typeof this.removeSkillOwner>>,
      Parameters<typeof this.removeSkillOwner>[0]
    >,
  ) {
    return useNamedMutation("removeSkillOwner", this.removeSkillOwner, options);
  }
}

export class UsersClient {
  search = async (
    params: NonNullable<
      Parameters<typeof usersApi.searchOktaUsersApiUsersSearchGet>[0]
    >,
    signal?: AbortSignal,
  ): Promise<
    AsyncEnvelopeData<typeof usersApi.searchOktaUsersApiUsersSearchGet>
  > =>
    unwrap(
      await usersApi.searchOktaUsersApiUsersSearchGet(params, {
        signal,
        cache: "no-store",
      }),
    );

  useSearch(
    params: Parameters<typeof this.search>[0],
    options?: QueryOptions<Awaited<ReturnType<typeof this.search>>>,
  ) {
    return useQuery({
      ...options,
      queryKey: ["studio", "users", "search", params],
      queryFn: ({ signal }) => this.search(params, signal),
      enabled:
        params.q?.trim() || params.search?.trim() ? options?.enabled : false,
    });
  }
}

export class FeedbackClient {
  list = async (
    params: Parameters<typeof evalApi.listFeedbackApiEvalFeedbackGet>[0],
    signal?: AbortSignal,
  ): Promise<
    AsyncEnvelopeData<typeof evalApi.listFeedbackApiEvalFeedbackGet>
  > =>
    unwrap(
      await evalApi.listFeedbackApiEvalFeedbackGet(params, {
        signal,
        cache: "no-store",
      }),
    );

  useList(
    params: Parameters<typeof this.list>[0],
    options?: QueryOptions<Awaited<ReturnType<typeof this.list>>>,
  ) {
    return useQuery({
      ...options,
      queryKey: ["studio", "eval", "feedback", "list", params],
      queryFn: ({ signal }) => this.list(params, signal),
      enabled: params.start_date && params.end_date ? options?.enabled : false,
    });
  }
}

export class ReviewerChatClient {
  createThread = async (
    body: Parameters<
      typeof reviewerChatApi.createReviewerThreadApiReviewerChatThreadsPost
    >[0],
  ): Promise<
    AsyncEnvelopeData<
      typeof reviewerChatApi.createReviewerThreadApiReviewerChatThreadsPost
    >
  > =>
    unwrap(
      await reviewerChatApi.createReviewerThreadApiReviewerChatThreadsPost(
        body,
      ),
    );

  streamRun = async (
    threadId: string,
    body: Parameters<
      typeof reviewerChatApi.streamReviewerRunApiReviewerChatThreadsThreadIdRunsStreamPost
    >[1],
  ): Promise<Response> =>
    studioFetchRaw(
      reviewerChatApi.getStreamReviewerRunApiReviewerChatThreadsThreadIdRunsStreamPostUrl(
        encodeURIComponent(threadId),
      ),
      {
        method: "POST",
        headers: {
          Accept: "text/event-stream",
          "Content-Type": "application/json",
        },
        body,
      },
    );
}

export class DashboardClient {
  overview = async (
    params?: Parameters<
      typeof dashboardApi.getDashboardOverviewApiDashboardOverviewGet
    >[0],
  ): Promise<
    AsyncEnvelopeData<
      typeof dashboardApi.getDashboardOverviewApiDashboardOverviewGet
    >
  > =>
    unwrap(
      await dashboardApi.getDashboardOverviewApiDashboardOverviewGet(params),
    );
}

export class StudioApiClient {
  readonly dashboard = new DashboardClient();
  readonly users = new UsersClient();
  readonly skills = new SkillsClient();
  readonly tools = new ToolsClient();
  readonly collections = new CollectionsClient();
  readonly agents = new AgentsClient();
  readonly rag = new RagClient();
  readonly eval = new EvalClient();
  readonly rbac = new RbacClient();
  readonly feedback = new FeedbackClient();
  readonly reviewerChat = new ReviewerChatClient();
}

export const apiClient = new StudioApiClient();
