// Legacy field names the table rows still consume — kept stable so the
// rendering code below doesn't need to change. Source values are mapped from
// the RAG API at fetch time.
export interface DataSourceDetail {
  id: string;
  datasource_type?: string;
  datasource_url?: string;
  datasource_name?: string;
  status?: string;
  last_modified_date?: string;
  last_modified_user?: string;
  collectionId?: string;
  created_by?: string;
  owners?: string[];
  classification?: string;
  pii_handling?: string;
  totalDocuments?: number;
  agentCount?: number;
  sourceSystem?: string;
  // Full wire payload, carried through for the quick-view popup. The fields
  // above are pre-mapped for the row's display; `raw` is what the popup reads.
  raw?: RagDataSourceWire;
}

export interface CollectionWithDetails {
  id: string;
  name: string;
  description?: string;
  status?: string;
  lastModifiedUser?: string;
  created_by?: string;
  agentCount?: number;
  agentsPreview?: string[];
  owner_email?: string;
  tags?: string[];
  raw?: RagCollectionWire;
}

// Wire shape returned by `/api/rag/data-sources` (data_source_configs rows).
// Carries every field surfaced in the quick-view popup; keep in sync with
// `_data_source_to_dict` in apps/api/rag/routes.py.
export interface RagDataSourceWire {
  id: string;
  name: string;
  description?: string | null;
  connector_id?: string;
  connector_type?: string;
  connector_values?: Record<string, unknown>;
  pii_handling?: string;
  classification?: string;
  chunking_strategy?: string;
  use_case?: string | null;
  tags?: string[];
  owners?: string[];
  exclusion_filters?: string[];
  status?: string;
  identity_hash?: string | null;
  collection_ids?: string[];
  total_documents?: number;
  source_system?: string;
  agent_count?: number;
  last_synced_at?: string;
  created_by?: string;
  created_at?: string;
  updated_by?: string | null;
  updated_at?: string;
  approved_by?: string | null;
  approved_at?: string | null;
}

// Wire shape returned by `/api/rag/collections` (data_collection_configs rows).
export interface RagCollectionWire {
  id: string;
  name: string;
  description?: string;
  version?: number;
  internal_id?: string;
  parent_id?: string | null;
  status?: string;
  config?: { skill_ids?: string[] } | null;
  data_source_ids?: string[];
  tags?: string[];
  owners?: string[];
  skill_ids?: string[];
  activated_at?: string | null;
  last_run_at?: string | null;
  next_run_at?: string | null;
  created_by?: string;
  created_at?: string;
  updated_by?: string | null;
  updated_at?: string;
  approved_by?: string | null;
  approved_at?: string | null;
}

export interface DataSourceWithCollection extends DataSourceDetail {
  collectionId?: string;
  collectionName: string;
  collectionDescription?: string;
  collectionStatus?: string;
}

export interface ConsumerBinding {
  consumer_kind: "agent" | "skill";
  consumer_external_id: string;
  consumer_name: string;
  collection_id: string;
  created_by?: string;
  created_at?: string;
  updated_by?: string;
  updated_at?: string;
}

export type TabView = "datasources" | "collections";
