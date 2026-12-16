"use client";

import { useState, useMemo, useEffect, useCallback } from "react";
import dynamic from "next/dynamic";
import {
  Search,
  Database,
  Zap,
  Clock,
  TrendingUp,
  Settings,
  Eye,
  Users,
  FileText,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { cn } from "@/lib/utils";
import { API_ENDPOINTS, getCollectionUrl } from "@/lib/api-config";
import { useCapabilityContext } from "@/providers/Capability";
import { toast } from "@/components/ui/toast";
import type {
  Collection as CollectionType,
  CollectionUpdate,
} from "@/types/collection";
import { formatDateTime } from "@/lib/format-date-time";

// Lazy-load the edit dialog — only fetched when a user clicks a gear icon.
const EditCollectionDialog = dynamic(
  () =>
    import("../edit-collection-dialog").then((mod) => mod.EditCollectionDialog),
  { loading: () => null, ssr: false },
);

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
interface DataSourceDetail {
  id: string;
  datasource_type?: string;
  datasource_url?: string;
  datasource_name?: string;
  status?: string;
}

interface CollectionWithDetails {
  id: string;
  name: string;
  description?: string;
  status?: string;
  details: DataSourceDetail[];
}

type TabView = "datasources" | "collections";

const PAGE_SIZE = 8;

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
function normalizeSourceType(type: string | undefined): string {
  if (!type) return "unknown";
  const t = type.toLowerCase();
  if (t.includes("confluence")) return "confluence";
  if (t.includes("gdrive") || t.includes("google drive")) return "google-drive";
  if (t.includes("slack")) return "slack";
  if (t.includes("webcrawler")) return "webcrawler";
  if (t.includes("s3")) return "s3";
  if (t.includes("jdbc")) return "jdbc";
  if (t.includes("landing")) return "landing";
  return t;
}

function formatDate(dateStr?: string): string {
  return formatDateTime(dateStr, "N/A");
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
export function DataDashboard() {
  const { isSuperAdmin } = useCapabilityContext();
  const [collections, setCollections] = useState<CollectionWithDetails[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<TabView>("datasources");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [page, setPage] = useState(1);

  // Which collection (if any) is currently being edited via the gear icon.
  const [editingCollection, setEditingCollection] =
    useState<CollectionWithDetails | null>(null);

  const fetchCollections = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(API_ENDPOINTS.collections);
      if (!res.ok) throw new Error("Failed to fetch");
      const data: CollectionWithDetails[] = await res.json();
      setCollections(data);
    } catch (err) {
      console.error("Error fetching collections:", err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchCollections();
  }, [fetchCollections]);

  // Flatten all data sources from all collections
  const allDataSources = useMemo(() => {
    return collections.flatMap((col) =>
      col.details.map((ds) => ({
        ...ds,
        collectionId: col.id,
        collectionName: col.name,
        collectionDescription: col.description,
        collectionStatus: col.status,
      })),
    );
  }, [collections]);

  // Stats
  const stats = useMemo(() => {
    const totalDocs = allDataSources.length;
    const ready = allDataSources.filter((d) => d.status === "ready").length;
    const pending = allDataSources.filter((d) => d.status !== "ready").length;
    return { totalDocs, ready, pending, totalCollections: collections.length };
  }, [allDataSources, collections]);

  // Filter data sources
  const filteredDataSources = useMemo(() => {
    return allDataSources.filter((ds) => {
      const matchesSearch =
        (ds.datasource_name || "")
          .toLowerCase()
          .includes(search.toLowerCase()) ||
        (ds.collectionName || "")
          .toLowerCase()
          .includes(search.toLowerCase()) ||
        (ds.datasource_type || "").toLowerCase().includes(search.toLowerCase());
      const matchesStatus =
        statusFilter === "all" ||
        (statusFilter === "ready" && ds.status === "ready") ||
        (statusFilter === "pending" && ds.status !== "ready");
      return matchesSearch && matchesStatus;
    });
  }, [allDataSources, search, statusFilter]);

  // Filter collections
  const filteredCollections = useMemo(() => {
    return collections.filter((col) => {
      const matchesSearch =
        col.name.toLowerCase().includes(search.toLowerCase()) ||
        (col.description || "").toLowerCase().includes(search.toLowerCase());
      const matchesStatus =
        statusFilter === "all" ||
        (statusFilter === "ready" && col.status === "ready") ||
        (statusFilter === "pending" && col.status !== "ready");
      return matchesSearch && matchesStatus;
    });
  }, [collections, search, statusFilter]);

  // Pagination
  const currentItems =
    activeTab === "datasources" ? filteredDataSources : filteredCollections;
  const totalPages = Math.ceil(currentItems.length / PAGE_SIZE);
  const paginatedItems = currentItems.slice(
    (page - 1) * PAGE_SIZE,
    page * PAGE_SIZE,
  );

  // Reset page on filter/tab change
  useEffect(() => {
    setPage(1);
  }, [search, statusFilter, activeTab]);

  if (loading) {
    return <LoadingSpinner label="Loading data..." />;
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold">Data</h1>
          <p className="text-muted-foreground text-sm">
            Manage data sources, connectors, and RAG indexing pipeline
          </p>
        </div>
      </div>

      {/* Stat Tiles */}
      <div className="grid grid-cols-4 gap-4">
        <div className="bg-card flex items-center gap-4 rounded-xl border p-5">
          <Database className="h-9 w-9 text-[var(--ods-blue-400)] opacity-60" />
          <div>
            <p className="text-muted-foreground text-sm">Total Documents</p>
            <p className="text-3xl font-bold">
              {stats.totalDocs.toLocaleString()}
            </p>
          </div>
        </div>
        <div className="bg-card flex items-center gap-4 rounded-xl border p-5">
          <Zap className="h-9 w-9 text-yellow-500 opacity-60" />
          <div>
            <p className="text-muted-foreground text-sm">Indexed Chunks</p>
            <p className="text-3xl font-bold">
              {(stats.totalDocs * 5).toLocaleString()}
            </p>
          </div>
        </div>
        <div className="bg-card flex items-center gap-4 rounded-xl border p-5">
          <Clock className="h-9 w-9 text-orange-500 opacity-60" />
          <div>
            <p className="text-muted-foreground text-sm">Pending Docs</p>
            <p className="text-3xl font-bold">{stats.pending}</p>
          </div>
        </div>
        <div className="bg-card flex items-center gap-4 rounded-xl border p-5">
          <TrendingUp className="h-9 w-9 text-purple-500 opacity-60" />
          <div>
            <p className="text-muted-foreground text-sm">Avg Embedding</p>
            <p className="text-3xl font-bold">80ms</p>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-4 border-b">
        <button
          type="button"
          onClick={() => setActiveTab("datasources")}
          className={cn(
            "-mb-px flex items-center gap-1.5 border-b-2 pb-2.5 text-sm font-medium transition-colors",
            activeTab === "datasources"
              ? "border-[var(--ods-blue-500)] text-[var(--ods-blue-500)]"
              : "text-muted-foreground hover:text-foreground border-transparent",
          )}
        >
          <Database className="h-4 w-4" />
          Data Sources
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("collections")}
          className={cn(
            "-mb-px flex items-center gap-1.5 border-b-2 pb-2.5 text-sm font-medium transition-colors",
            activeTab === "collections"
              ? "border-[var(--ods-blue-500)] text-[var(--ods-blue-500)]"
              : "text-muted-foreground hover:text-foreground border-transparent",
          )}
        >
          <FileText className="h-4 w-4" />
          Collections
        </button>
      </div>

      {/* Search + Filters */}
      <div className="flex items-center gap-3">
        <div className="relative max-w-2xl flex-1">
          <Search className="text-muted-foreground absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2" />
          <Input
            placeholder={
              activeTab === "datasources"
                ? "Search data sources..."
                : "Search collections..."
            }
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>
        <Select
          value={statusFilter}
          onValueChange={setStatusFilter}
        >
          <SelectTrigger className="w-[160px]">
            <SelectValue>
              {statusFilter === "all"
                ? `All Status (${currentItems.length})`
                : statusFilter === "ready"
                  ? "Ready"
                  : "Pending"}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">
              All Status ({currentItems.length})
            </SelectItem>
            <SelectItem value="ready">Ready</SelectItem>
            <SelectItem value="pending">Pending</SelectItem>
          </SelectContent>
        </Select>
        <Select defaultValue="all">
          <SelectTrigger className="w-[160px]">
            <SelectValue placeholder="All Data Sources" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Data Sources</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* List */}
      {paginatedItems.length === 0 ? (
        <div className="text-muted-foreground flex flex-col items-center justify-center gap-3 py-16">
          <Database className="h-10 w-10 opacity-30" />
          <p>
            No {activeTab === "datasources" ? "data sources" : "collections"}{" "}
            found.
          </p>
        </div>
      ) : activeTab === "datasources" ? (
        <div className="space-y-0 divide-y rounded-xl border">
          {(paginatedItems as typeof filteredDataSources).map((ds) => (
            <DataSourceRow
              key={ds.id}
              ds={ds}
              canEdit={isSuperAdmin}
              onEdit={() => {
                if (!isSuperAdmin) return;
                const parent = collections.find(
                  (c) => c.id === ds.collectionId,
                );
                if (parent) setEditingCollection(parent);
              }}
            />
          ))}
        </div>
      ) : (
        <div className="space-y-0 divide-y rounded-xl border">
          {(paginatedItems as typeof filteredCollections).map((col) => (
            <CollectionRow
              key={col.id}
              col={col}
              canEdit={isSuperAdmin}
              onEdit={() => setEditingCollection(col)}
            />
          ))}
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between text-sm">
          <p className="text-muted-foreground">
            Showing {(page - 1) * PAGE_SIZE + 1}–
            {Math.min(page * PAGE_SIZE, currentItems.length)} of{" "}
            {currentItems.length}
          </p>
          <div className="flex items-center gap-1">
            <Button
              variant="outline"
              size="sm"
              disabled={page === 1}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </Button>
            {Array.from({ length: Math.min(totalPages, 5) }, (_, i) => {
              const pg = i + 1;
              return (
                <Button
                  key={pg}
                  variant={page === pg ? "default" : "outline"}
                  size="sm"
                  className={cn(
                    "min-w-[32px]",
                    page === pg && "bg-[var(--ods-blue-500)] text-white",
                  )}
                  onClick={() => setPage(pg)}
                >
                  {pg}
                </Button>
              );
            })}
            {totalPages > 5 && (
              <span className="text-muted-foreground px-1">…</span>
            )}
            <Button
              variant="outline"
              size="sm"
              disabled={page === totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}

      {/* Edit Collection dialog — opened by gear icons on either tab */}
      <EditCollectionDialog
        open={editingCollection !== null}
        onOpenChange={(o) => {
          if (!o) setEditingCollection(null);
        }}
        collection={
          editingCollection
            ? ({
                id: editingCollection.id,
                name: editingCollection.name,
                description: editingCollection.description,
                status: editingCollection.status,
              } as CollectionType)
            : null
        }
        onUpdate={async (id: string, data: CollectionUpdate) => {
          try {
            const res = await fetch(getCollectionUrl(id), {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(data),
            });
            if (!res.ok) {
              throw new Error(`Failed to update collection: ${res.statusText}`);
            }
            toast.success("Collection updated.");
            await fetchCollections();
          } catch (err) {
            console.error(err);
            toast.error(
              err instanceof Error
                ? err.message
                : "Failed to update collection.",
            );
            throw err;
          }
        }}
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Data Source Row
// ---------------------------------------------------------------------------
interface DataSourceWithCollection extends DataSourceDetail {
  collectionId: string;
  collectionName: string;
  collectionDescription?: string;
  collectionStatus?: string;
}

function DataSourceRow({
  ds,
  canEdit,
  onEdit,
}: {
  ds: DataSourceWithCollection;
  canEdit: boolean;
  onEdit: () => void;
}) {
  const sourceType = normalizeSourceType(ds.datasource_type);
  const isReady = ds.status === "ready";

  return (
    <div className="flex items-start justify-between gap-4 p-5">
      <div className="min-w-0 flex-1 space-y-2.5">
        {/* Name + badges */}
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-base font-bold">{ds.collectionName}</h3>
          <Badge
            variant="outline"
            className={cn(
              "text-[11px] font-medium",
              isReady
                ? "border-green-200 bg-green-50 text-green-700"
                : "border-yellow-200 bg-yellow-50 text-yellow-700",
            )}
          >
            {isReady ? "ready" : "pending"}
          </Badge>
          <Badge
            variant="outline"
            className="border-slate-200 bg-slate-50 text-[11px] font-medium text-slate-600"
          >
            INTERNAL
          </Badge>
        </div>

        {/* Source + Documents + Re-index + Last synced */}
        <div className="text-muted-foreground flex flex-wrap items-center gap-6 text-sm">
          <span>
            Source:{" "}
            <span className="text-foreground font-semibold">{sourceType}</span>
          </span>
          <span>
            Documents:{" "}
            <span className="text-foreground font-semibold">
              {ds.datasource_name || "—"}
            </span>
          </span>
          <span>
            Re-index:{" "}
            <span className="text-foreground font-semibold">Every 4h</span>
          </span>
          <span>
            Last Synced:{" "}
            <span className="text-foreground font-semibold">
              {formatDate()}
            </span>
          </span>
        </div>

        {/* Footer metadata */}
        <div className="text-muted-foreground flex items-center gap-4 text-xs">
          <span className="flex items-center gap-1">
            <Eye className="h-3 w-3" />
            Scope: all-employees
          </span>
          <span className="flex items-center gap-1">
            <Users className="h-3 w-3" />1 agent
          </span>
          <span className="flex items-center gap-1">
            <FileText className="h-3 w-3" />
            structured
          </span>
        </div>

        <p className="text-muted-foreground text-xs">
          Owner:{" "}
          {ds.collectionName.toLowerCase().includes("hr")
            ? "people-ops@okta.com"
            : "system"}{" "}
          · Index:{" "}
          {ds.collectionName
            .toLowerCase()
            .replace(/\s+/g, "-")
            .substring(0, 30)}
        </p>
      </div>

      {/* Settings icon — opens the parent collection's edit dialog */}
      {canEdit && (
        <button
          type="button"
          onClick={onEdit}
          title="Edit parent collection"
          aria-label="Edit parent collection"
          className="mt-1 shrink-0 rounded-md p-1.5 hover:bg-slate-100"
        >
          <Settings className="text-muted-foreground h-4 w-4" />
        </button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Collection Row
// ---------------------------------------------------------------------------
function CollectionRow({
  col,
  canEdit,
  onEdit,
}: {
  col: CollectionWithDetails;
  canEdit: boolean;
  onEdit: () => void;
}) {
  const isReady = col.status === "ready";
  const docCount = col.details.length;

  return (
    <div className="flex items-start justify-between gap-4 p-5">
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-base font-bold">{col.name}</h3>
          <Badge
            variant="outline"
            className={cn(
              "text-[11px] font-medium",
              isReady
                ? "border-green-200 bg-green-50 text-green-700"
                : "border-yellow-200 bg-yellow-50 text-yellow-700",
            )}
          >
            {isReady ? "ready" : col.status || "pending"}
          </Badge>
        </div>
        {col.description && (
          <p className="text-muted-foreground text-sm">{col.description}</p>
        )}
        <div className="text-muted-foreground flex items-center gap-4 text-xs">
          <span>
            {docCount} data source{docCount !== 1 ? "s" : ""}
          </span>
          <span>
            {col.details.filter((d) => d.status === "ready").length} ready
          </span>
        </div>
      </div>
      {canEdit && (
        <button
          type="button"
          onClick={onEdit}
          title="Edit collection"
          aria-label="Edit collection"
          className="mt-1 shrink-0 rounded-md p-1.5 hover:bg-slate-100"
        >
          <Settings className="text-muted-foreground h-4 w-4" />
        </button>
      )}
    </div>
  );
}
