export const CollectionSource = {
  Kendra: "Kendra",
  UDP: "UDP",
} as const;

export type CollectionSource =
  (typeof CollectionSource)[keyof typeof CollectionSource];

const COLLECTION_SOURCE_VALUES = new Set<string>(
  Object.values(CollectionSource),
);

export function parseCollectionSource(value: unknown): CollectionSource | "" {
  return typeof value === "string" && COLLECTION_SOURCE_VALUES.has(value)
    ? (value as CollectionSource)
    : "";
}

export interface UnifiedCollectionDetail {
  id: string;
  datasource_name?: string;
  datasource_type?: string;
  datasource_url?: string;
  status?: string;
}

export interface UnifiedCollectionOption {
  dataSourceIds?: string[];
  id: string;
  name: string;
  owners?: string[];
  description?: string;
  status?: string;
  source: CollectionSource;
  details?: UnifiedCollectionDetail[];
}
