"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ChevronDown,
  ChevronRight,
  Shield,
  Database,
  Lock,
} from "lucide-react";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import {
  getRagDocumentChunksUrl,
  getRagDocumentPermissionsUrl,
} from "@/lib/api-config";
import { formatDateTime } from "@/lib/format-date-time";

interface Chunk {
  doc_id: string;
  index: string;
  chunk_text: string;
  section: string | null;
  chunk_index: number | null;
  metadata: Record<string, unknown>;
}

interface Grant {
  principal: string;
  relation: string;
  applied_at: string | null;
}

interface ChunksResponse {
  source_item_id: string;
  fga_object_id: string | null;
  index: string;
  total_chunks: number;
  chunks: Chunk[];
  note?: string;
}

interface PermissionsResponse {
  source_item_id: string;
  fga_object_id: string | null;
  fga_sync_status: string | null;
  sensitivity_tier: string | null;
  grants: Grant[];
}

function fmt(iso: string | null | undefined): string {
  return formatDateTime(iso, "—");
}

function ExpandableChunk({ chunk, idx }: { chunk: Chunk; idx: number }) {
  const [expanded, setExpanded] = useState(false);
  const preview = chunk.chunk_text?.slice(0, 300);
  const hasMore = (chunk.chunk_text?.length ?? 0) > 300;

  return (
    <div className="space-y-1.5 rounded-md border p-3 text-sm">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 text-xs text-slate-500">
          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono">
            #{idx + 1}
          </span>
          {chunk.section && (
            <span className="font-medium text-slate-600">{chunk.section}</span>
          )}
          <span className="text-slate-400">{chunk.index}</span>
          <span className="font-mono text-[10px] text-slate-400">
            {chunk.doc_id}
          </span>
        </div>
      </div>
      <p className="leading-relaxed whitespace-pre-wrap text-slate-700">
        {expanded ? chunk.chunk_text : preview}
        {hasMore && !expanded && "…"}
      </p>
      {hasMore && (
        <button
          onClick={() => setExpanded((v) => !v)}
          className="flex items-center gap-1 text-xs text-blue-500 hover:underline"
        >
          {expanded ? (
            <ChevronDown className="h-3 w-3" />
          ) : (
            <ChevronRight className="h-3 w-3" />
          )}
          {expanded ? "Show less" : "Show full chunk"}
        </button>
      )}
    </div>
  );
}

export default function DocumentDetailPage() {
  return null;

  /* eslint-disable no-unreachable -- page intentionally stubbed above */
  const { id, doc_id } = useParams<{ id: string; doc_id: string }>();

  const [chunks, setChunks] = useState<ChunksResponse | null>(null);
  const [perms, setPerms] = useState<PermissionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [serverError, setServerError] = useState(false);

  useEffect(() => {
    setLoading(true);
    setError(null);
    setForbidden(false);
    setServerError(false);

    let hasForbidden = false;
    let hasServerError = false;

    Promise.all([
      fetch(getRagDocumentChunksUrl(doc_id)).then(async (r) => {
        if (r.status === 403) {
          hasForbidden = true;
          throw new Error("Access denied");
        }
        if (r.status === 502) {
          hasServerError = true;
          throw new Error("Authorization check failed");
        }
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      }),
      fetch(getRagDocumentPermissionsUrl(doc_id)).then(async (r) => {
        if (r.status === 403) {
          hasForbidden = true;
          throw new Error("Access denied");
        }
        if (r.status === 502) {
          hasServerError = true;
          throw new Error("Authorization check failed");
        }
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      }),
    ])
      .then(([c, p]) => {
        setChunks(c);
        setPerms(p);
      })
      .catch((e) => {
        if (hasForbidden) {
          setForbidden(true);
        } else if (hasServerError) {
          setServerError(true);
        } else {
          setError(e instanceof Error ? e.message : "Failed to load document");
        }
      })
      .finally(() => setLoading(false));
  }, [doc_id]);

  const fgaStatus = perms?.fga_sync_status;
  const FGA_STATUS_COLORS: Record<string, string> = {
    synced: "bg-green-100 text-green-700",
    pending: "bg-yellow-100 text-yellow-700",
    failed: "bg-red-100 text-red-700",
  };

  return (
    <div className="container mx-auto space-y-6 p-6">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-sm text-slate-500">
        <Link
          href="/udp-rag"
          className="hover:text-foreground"
        >
          UDP Data
        </Link>
        <span>/</span>
        <Link
          href={`/udp-rag/sources/${id}/documents`}
          className="hover:text-foreground"
        >
          Documents
        </Link>
        <span>/</span>
        <span className="font-mono text-xs">{doc_id}</span>
      </div>

      {loading && (
        <div className="flex justify-center py-16">
          <LoadingSpinner label="Loading document…" />
        </div>
      )}
      {forbidden && (
        <div className="rounded-md border border-orange-200 bg-orange-50 px-4 py-3 text-sm text-orange-700">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4" />
            <span>
              <strong>Access denied.</strong> You do not have permission to view
              this document.
            </span>
          </div>
        </div>
      )}
      {serverError && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          <strong>Server error.</strong> Unable to load document. Please try
          again later.
        </div>
      )}
      {error && !forbidden && !serverError && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {!loading && !forbidden && !serverError && !error && (
        <>
          {/* Meta row */}
          {perms && (
            <div className="flex flex-wrap items-center gap-3 text-sm">
              {perms.fga_object_id && (
                <span className="rounded bg-slate-100 px-2 py-1 font-mono text-xs">
                  {perms.fga_object_id}
                </span>
              )}
              {fgaStatus && (
                <span
                  className={`rounded px-2 py-0.5 text-xs font-medium ${FGA_STATUS_COLORS[fgaStatus] ?? "bg-slate-100 text-slate-600"}`}
                >
                  FGA: {fgaStatus}
                </span>
              )}
              {perms.sensitivity_tier && (
                <span className="rounded border border-orange-100 bg-orange-50 px-2 py-0.5 text-xs font-medium text-orange-700">
                  {perms.sensitivity_tier}
                </span>
              )}
              {chunks?.index && (
                <span className="flex items-center gap-1 text-xs text-slate-500">
                  <Database className="h-3 w-3" /> {chunks.index}
                </span>
              )}
            </div>
          )}

          {/* Chunks section */}
          <section className="space-y-3">
            <div className="flex items-center gap-2">
              <h2 className="text-base font-semibold">Chunks</h2>
              <span className="text-xs text-slate-400">
                {chunks?.note
                  ? `(${chunks.note})`
                  : chunks?.total_chunks != null
                    ? `${chunks.total_chunks} chunk${chunks.total_chunks !== 1 ? "s" : ""}`
                    : ""}
              </span>
            </div>

            {!chunks?.chunks?.length ? (
              <div className="rounded-md border border-dashed py-10 text-center text-sm text-slate-400">
                {chunks?.note ??
                  "No chunks found in OpenSearch for this document."}
              </div>
            ) : (
              <div className="space-y-2">
                {chunks.chunks.map((c, i) => (
                  <ExpandableChunk
                    key={c.doc_id}
                    chunk={c}
                    idx={i}
                  />
                ))}
              </div>
            )}
          </section>

          {/* FGA permissions section */}
          <section className="space-y-3">
            <div className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-slate-500" />
              <h2 className="text-base font-semibold">FGA Permissions</h2>
              <span className="text-xs text-slate-400">
                {perms?.grants?.length
                  ? `${perms.grants.length} grant${perms.grants.length !== 1 ? "s" : ""}`
                  : ""}
              </span>
            </div>

            {!perms?.grants?.length ? (
              <div className="rounded-md border border-dashed py-8 text-center text-sm text-slate-400">
                No FGA grants found for this document.
              </div>
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 text-xs font-medium tracking-wide text-slate-500 uppercase">
                    <tr>
                      <th className="px-4 py-3 text-left">Principal</th>
                      <th className="px-4 py-3 text-left">Relation</th>
                      <th className="px-4 py-3 text-left">Applied</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {perms.grants.map((g, i) => {
                      const isGroup = g.principal.startsWith("group:");
                      return (
                        <tr
                          key={i}
                          className="hover:bg-slate-50"
                        >
                          <td className="px-4 py-3">
                            <span
                              className={`mr-1.5 inline-block rounded px-1.5 py-0.5 font-mono text-xs ${isGroup ? "bg-purple-50 text-purple-700" : "bg-blue-50 text-blue-700"}`}
                            >
                              {isGroup ? "group" : "user"}
                            </span>
                            {g.principal.replace(/^(group:|user:)/, "")}
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-slate-500">
                            {g.relation}
                          </td>
                          <td className="px-4 py-3 text-xs whitespace-nowrap text-slate-400">
                            {fmt(g.applied_at)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
  /* eslint-enable no-unreachable */
}
