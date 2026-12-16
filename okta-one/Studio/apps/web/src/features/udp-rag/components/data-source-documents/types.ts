export type DocumentPipeline = {
  status: string | null;
  error_summary: string | null;
  last_indexed_at: string | null;
  last_embedded_at: string | null;
  last_chunked_at: string | null;
};

export type DocumentRow = {
  id: string;
  title: string | null;
  content_url: string | null;
  item_type: string | null;
  external_id: string | null;
  first_indexed_at: string | null;
  pipeline: DocumentPipeline | null;
};
