import { useEffect, useState } from "react";
import { apiClient } from "@/lib/apiClient";
import type { RagCollectionWire, RagDataSourceWire } from "@/types/rag";
import {
  CollectionSource,
  type UnifiedCollectionDetail,
  type UnifiedCollectionOption,
} from "./unified-collection";
import { collectionsTranslations } from "./translations";

interface KendraCollectionDetail {
  id: string;
  datasource_type?: string;
  datasource_url?: string;
  datasource_name?: string;
  status?: string;
}

interface KendraCollectionWire {
  id: string;
  name: string;
  description?: string;
  status?: string;
  details?: KendraCollectionDetail[];
}

interface UseAllCollectionsResult {
  collections: UnifiedCollectionOption[];
  loading: boolean;
  error: Error | null;
}

const mapKendra = (c: KendraCollectionWire): UnifiedCollectionOption => ({
  id: c.id,
  name: c.name,
  description: c.description,
  status: c.status,
  source: CollectionSource.Kendra,
  details: c.details?.map<UnifiedCollectionDetail>((d) => ({
    id: d.id,
    datasource_name: d.datasource_name,
    datasource_type: d.datasource_type,
    datasource_url: d.datasource_url,
    status: d.status,
  })),
});

const mapUdpDataSource = (d: RagDataSourceWire): UnifiedCollectionDetail => ({
  id: d.id,
  datasource_name: d.name,
  datasource_type: d.connector_type,
  status: d.status,
});

const mapUdp = (
  c: RagCollectionWire,
  dsByCollection: Map<string, RagDataSourceWire[]>,
): UnifiedCollectionOption => ({
  dataSourceIds: c.data_source_ids,
  id: c.id,
  name: c.name,
  owners: c.owners,
  description: c.description,
  status: c.status,
  source: CollectionSource.UDP,
  details: (dsByCollection.get(c.id) ?? []).map(mapUdpDataSource),
});

export function useAllCollections(): UseAllCollectionsResult {
  const [collections, setCollections] = useState<UnifiedCollectionOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [kendraResult, udpResult, udpDataSourcesResult] =
          await Promise.allSettled([
            apiClient.collections.list() as Promise<KendraCollectionWire[]>,
            apiClient.rag.listCollections() as Promise<RagCollectionWire[]>,
            apiClient.rag.listDataSources() as Promise<RagDataSourceWire[]>,
          ]);
        if (cancelled) return;

        // Surface an error if all requests failed (partial failures are fine —
        // e.g. RAG 503 when unconfigured — but total failure should be visible).
        if (
          kendraResult.status === "rejected" &&
          udpResult.status === "rejected" &&
          udpDataSourcesResult.status === "rejected"
        ) {
          setError(
            kendraResult.reason instanceof Error
              ? kendraResult.reason
              : new Error(collectionsTranslations.errors.loadFailed()),
          );
          return;
        }

        const kendra =
          kendraResult.status === "fulfilled" ? kendraResult.value : [];
        const udp = udpResult.status === "fulfilled" ? udpResult.value : [];
        const udpDataSources =
          udpDataSourcesResult.status === "fulfilled"
            ? udpDataSourcesResult.value
            : [];

        const dsByCollection = new Map<string, RagDataSourceWire[]>();
        for (const ds of udpDataSources) {
          for (const cid of ds.collection_ids ?? []) {
            const list = dsByCollection.get(cid) ?? [];
            list.push(ds);
            dsByCollection.set(cid, list);
          }
        }

        setCollections([
          ...kendra.map(mapKendra),
          ...udp
            .filter((c) => c.status !== "archived")
            .map((c) => mapUdp(c, dsByCollection)),
        ]);
      } catch (e) {
        if (cancelled) return;
        setError(e instanceof Error ? e : new Error(String(e)));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return { collections, loading, error };
}
