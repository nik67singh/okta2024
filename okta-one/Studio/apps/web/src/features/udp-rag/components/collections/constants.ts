import { TransitionStatus } from "@/lib/apiClient";

export const DEFAULT_CREATE_COLLECTION_PAGE_SIZE = 5;
// Loaded through useListDataSources.
//
// status: active only lists sources past review and activated
export const DATA_SOURCES_LIST_QUERY_PARAMS = {
  status: TransitionStatus.active,
};
