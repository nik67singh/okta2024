"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { PageErrorCallout } from "@/components/common/feedback";
import { DataSourceEditor } from "@/features/udp-rag/components/data-source-editor";
import { WorkflowStepperSkeleton } from "@/components/common/workflow-stepper";
import { useReturnTo } from "@/components/common/navigation/useReturnTo";
import { dataSourceEditorTranslations as t } from "@/features/udp-rag/components/data-source-editor/translations";
import { getRagDataSourceUrl } from "@/lib/api-config";
import { isRagStatusEditable } from "@/types/studio-status";

interface RawDataSource {
  id: string;
  name: string;
  connector_type?: string;
  connector_values?: Record<string, unknown> | null;
  pii_handling?: string;
  classification?: string;
  use_case?: string;
  tags?: string[];
  owners?: string[];
  exclusion_filters?: string[];
  status?: string;
  created_by?: string;
  rejection_reason?: string | null;
}

export default function EditDataSourcePage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const dataSourceId = params.id;
  const { returnTo } = useReturnTo("/udp-rag", "/udp-rag?tab=data-sources");

  const [loading, setLoading] = useState(true);
  const [hasLoadError, setHasLoadError] = useState(false);
  const [initialData, setInitialData] = useState<Record<
    string,
    unknown
  > | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const res = await fetch(getRagDataSourceUrl(dataSourceId));
        if (!res.ok) throw new Error("Failed to fetch data source");
        const ds: RawDataSource = await res.json();

        // Only draft/rejected data sources permit owner edits (mirrors the
        // backend's VALID_TRANSITIONS map) — everything else is read-only.
        if (ds.status && !isRagStatusEditable(ds.status)) {
          router.replace("/udp-rag");
          return;
        }

        const sourceConfig: Record<string, string> = {};
        for (const [k, v] of Object.entries(ds.connector_values ?? {})) {
          sourceConfig[k] = v == null ? "" : String(v);
        }

        const allowedPiiPolicies = ["redact", "allow", "drop"] as const;
        type AllowedPiiPolicy = (typeof allowedPiiPolicies)[number];
        const piiPolicy: AllowedPiiPolicy = allowedPiiPolicies.includes(
          (ds.pii_handling ?? "") as AllowedPiiPolicy,
        )
          ? (ds.pii_handling as AllowedPiiPolicy)
          : "allow";

        setInitialData({
          name: ds.name ?? "",
          description: ds.use_case ?? "",
          ownerEmails: ds.owners ?? [],
          sourceType: ds.connector_type ?? "",
          dbDataSourceType: ds.connector_type ?? "",
          sourceConfig,
          sourceName: ds.name ?? "",
          customTags: ds.tags ?? [],
          exclusionFilters: ds.exclusion_filters ?? [],
          classification: ds.classification ?? "INTERNAL",
          piiPolicy,
          status: ds.status,
          rejectionReason: ds.rejection_reason ?? null,
        });
      } catch {
        setHasLoadError(true);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [dataSourceId, router]);

  if (loading) {
    return (
      <WorkflowStepperSkeleton
        backLink={{ href: returnTo, label: t.title.backLink() }}
        label={t.loading.dataSource()}
      />
    );
  }

  if (hasLoadError) {
    return (
      <PageErrorCallout
        testId="edit-data-source-page-error"
        text={t.loadError.description()}
        title={t.loadError.title()}
      />
    );
  }

  return (
    <>
      <DataSourceEditor
        mode="edit"
        initialData={initialData ?? {}}
        documentId={dataSourceId}
      />
    </>
  );
}
