"use client";

import React from "react";
import {
  FlaskConical,
  Search,
  Sparkles,
  FileSearch,
  ShieldCheck,
  History,
  BarChart3,
  Wand2,
  LineChart,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { MarkdownText } from "@/components/ui/markdown-text";
import EvalResultsTab from "@/features/test/eval-results-tab";
import {
  SourceCards,
  type RagResult,
} from "@/features/test/components/source-cards";
import { Flowchart } from "@/features/test/components/flowchart";
import { AnswerSources } from "@/features/test/components/answer-sources";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { CollectionSource } from "@/features/collections/unified-collection";
import { useAuthContext } from "@/providers/Auth";
import { isTestRagAdmin } from "@/lib/rag-groups";
import {
  getSkillStatus,
  getSkillStatusLabel,
  parseSkillStatus,
} from "@/features/skills/skill-status";
import type { SkillStatus } from "@/types/studio-status";

// RagResult / RagScores live in features/test/components/source-cards (shared with the
// Search tab and the Ask answer's inline source cards). Other shapes mirror the RAG MCP
// tools (ask_rag_agent / get_answer_sources).
interface RagSearchResponse {
  query_id?: string;
  total_retrieved?: number;
  total_permitted?: number;
  fga_filtered_count?: number;
  retrieval_ms?: number;
  total_ms?: number;
  results?: RagResult[];
}
// One row of get_answer_sources (rag_query_sources).
interface RagSource {
  rank?: number;
  title?: string;
  content_url?: string;
  space_key?: string;
  source_system?: string;
  bm25_score?: number;
  ann_score?: number;
  combined_score?: number;
  fga_permitted?: boolean;
  chunk_text?: string;
  s3_key?: string;
}
interface RagSourcesResponse {
  query_id?: string;
  sources?: RagSource[];
}
// One row from /api/rag/collections (data_collection_configs). Kept only as an
// id → name lookup so skill chips can show their pinned collection's name.
interface RagCollection {
  id: string;
  name: string;
  description?: string;
  status?: string;
}
// One row from /api/fastapi/expert-agents (GET /api/skills), filtered to
// collection_source === "UDP" — an Expert Agent pinned to a UDP RAG collection.
interface UdpSkill {
  skill_id: string;
  skill_name: string;
  skill_description?: string;
  status?: string;
  collection_id?: string;
  collection_source?: string;
}
// Skill statuses considered "usable" for testing — mirrors
// features/skills/components/skills-dashboard/index.tsx.
const USABLE_SKILL_STATUSES: ReadonlySet<SkillStatus> = new Set([
  "active",
  "staging",
  "draft",
]);
function isUsableSkill(skill: UdpSkill) {
  // A skill with no status is left out rather than read as a draft.
  const status = skill.status?.trim() ? parseSkillStatus(skill) : undefined;
  return status !== undefined && USABLE_SKILL_STATUSES.has(status);
}
interface RagAccess {
  enabled: boolean;
  authenticated: boolean;
  isAdmin: boolean;
}
// fga_list_tuples row
interface FgaTuple {
  user: string;
  relation: string;
  object: string;
}
// list_recent_queries row
interface AuditRow {
  id?: string;
  user_id?: string;
  query_text?: string;
  chunks_before_fga?: number;
  chunks_after_fga?: number;
  total_latency_ms?: number;
  created_at?: string;
}
// ingestion_stats
interface StatsSource {
  source_system?: string;
  items?: number;
  ingested?: number;
  last_synced_at?: string;
}
interface StatsIndex {
  source_system?: string;
  index?: string;
  chunks?: number;
}
interface StatsResponse {
  sources?: StatsSource[];
  indices?: StatsIndex[];
  totals?: Record<string, number | null>;
}

const RAG_BASE = "/api/fastapi/rag";

// ── AG-UI: the Ask answer is an ordered list of parts. Text parts hold streamed
// markdown; ui parts are backend-driven components looked up in UI_REGISTRY. This is
// the seam the (eventual) LangGraph backend plugs into — it emits the same SSE frames.
type AnswerPart =
  | { kind: "text"; text: string }
  | { kind: "ui"; component: string; props: unknown };

const UI_REGISTRY: Record<
  string,
  React.FC<{ props: any; isAdmin: boolean }>
> = {
  source_cards: ({ props, isAdmin }) => (
    <SourceCards
      results={props?.sources ?? []}
      isAdmin={isAdmin}
    />
  ),
  flowchart: ({ props }) => <Flowchart mermaid={props?.mermaid ?? ""} />,
  answer_sources: ({ props }) => (
    <AnswerSources sources={props?.sources ?? []} />
  ),
};

// Append streamed text to the trailing text part, or start a new one (so ui parts
// emitted mid-stream keep their position in the ordered list).
function appendText(parts: AnswerPart[], text: string): AnswerPart[] {
  const last = parts[parts.length - 1];
  if (last?.kind === "text") {
    return [...parts.slice(0, -1), { kind: "text", text: last.text + text }];
  }
  return [...parts, { kind: "text", text }];
}

function renderPart(part: AnswerPart, idx: number, isAdmin: boolean) {
  if (part.kind === "text") {
    return <MarkdownText key={idx}>{part.text}</MarkdownText>;
  }
  const Comp = UI_REGISTRY[part.component];
  return Comp ? (
    <Comp
      key={idx}
      props={part.props}
      isAdmin={isAdmin}
    />
  ) : null;
}

export default function TestRagPage(): React.ReactNode {
  const { permissions, isLoading: authLoading } = useAuthContext();
  const capabilityLoading = authLoading;
  // Same group gate the API enforces (require_rag_admin) and the nav filters on.
  const canAccess = isTestRagAdmin(permissions);
  const [access, setAccess] = React.useState<RagAccess | null>(null);
  const [tab, setTab] = React.useState<string>("search");
  const [query, setQuery] = React.useState("");
  const [k, setK] = React.useState(5);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [search, setSearch] = React.useState<RagSearchResponse | null>(null);
  // Ask tab streams into an ordered parts[] (text + inline ui components).
  const [askParts, setAskParts] = React.useState<AnswerPart[]>([]);
  const [askBusy, setAskBusy] = React.useState(false);
  const [askErr, setAskErr] = React.useState<string | null>(null);
  const [askQueryId, setAskQueryId] = React.useState("");
  // query_id chosen from the Audit tab to inspect in the Sources tab.
  const [inspectQueryId, setInspectQueryId] = React.useState("");
  // Skill picker (shared across Search / Ask / Playground). Empty = search all
  // collections. The selected skill's skill_id is forwarded as `x-skill-name`
  // so the RAG MCP can resolve the collection it's pinned to.
  const [collectionCatalog, setCollectionCatalog] = React.useState<
    RagCollection[]
  >([]);
  const [skillCatalog, setSkillCatalog] = React.useState<UdpSkill[]>([]);
  const [selectedSkillId, setSelectedSkillId] = React.useState<string | null>(
    null,
  );

  React.useEffect(() => {
    fetch(`${RAG_BASE}/access`)
      .then((r) => r.json())
      .then(setAccess)
      .catch(() =>
        setAccess({ enabled: false, authenticated: false, isAdmin: false }),
      );
  }, []);

  React.useEffect(() => {
    fetch("/api/fastapi/rag/collections")
      .then((r) => (r.ok ? r.json() : []))
      .then((d: RagCollection[] | { items?: RagCollection[] }) => {
        const items = Array.isArray(d) ? d : ((d as any).items ?? []);
        setCollectionCatalog(items);
      })
      .catch(() => setCollectionCatalog([]));
  }, []);

  React.useEffect(() => {
    fetch("/api/fastapi/expert-agents")
      .then((r) => (r.ok ? r.json() : []))
      .then((d: UdpSkill[] | { items?: UdpSkill[] }) => {
        const items: UdpSkill[] = Array.isArray(d)
          ? d
          : ((d as any).items ?? []);
        setSkillCatalog(
          items.filter(
            (s: UdpSkill) =>
              s.collection_source === CollectionSource.UDP && isUsableSkill(s),
          ),
        );
      })
      .catch(() => setSkillCatalog([]));
  }, []);

  const isAdmin = !!access?.isAdmin;
  // The most recent query_id from either tab — feeds the admin Sources inspector.
  const lastQueryId = search?.query_id || askQueryId || "";

  async function runSearch(e?: React.FormEvent) {
    e?.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    setSearch(null);
    try {
      const r = await fetch(`${RAG_BASE}/search`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(selectedSkillId ? { "x-skill-name": selectedSkillId } : {}),
        },
        body: JSON.stringify({ query, k, collection_ids: null }),
      });
      if (!r.ok) {
        throw new Error(`${r.status}: ${(await r.text()).slice(0, 300)}`);
      }
      setSearch(await r.json());
    } catch (err: any) {
      setError(err?.message ?? "Request failed");
    } finally {
      setLoading(false);
    }
  }

  async function runAsk(e?: React.FormEvent) {
    e?.preventDefault();
    if (!query.trim()) return;
    setAskBusy(true);
    setAskErr(null);
    setAskParts([]);
    try {
      const { queryId } = await streamAsk(
        { query, k, collection_ids: null },
        (t) => setAskParts((prev) => appendText(prev, t)),
        (component, props) =>
          setAskParts((prev) => [...prev, { kind: "ui", component, props }]),
        selectedSkillId,
      );
      if (queryId) setAskQueryId(queryId);
    } catch (err: any) {
      setAskErr(err?.message ?? "Request failed");
    } finally {
      setAskBusy(false);
    }
  }

  if (capabilityLoading) {
    return (
      <div className="container mx-auto p-6">
        <LoadingSpinner label="Loading permissions..." />
      </div>
    );
  }

  if (!canAccess) {
    return (
      <div className="container mx-auto max-w-4xl p-6">
        <div className="border-destructive/40 bg-destructive/10 text-destructive rounded-lg border p-4 text-sm">
          You do not have permission to access Test UDP RAG.
        </div>
      </div>
    );
  }

  if (access && !access.enabled) {
    return (
      <div className="container mx-auto p-6">
        <EmptyState
          title="Test RAG is not configured"
          body="UDP_RAG_SERVICE_URL isn't set for this environment. Ask an admin to point the Studio API at the RAG MCP endpoint."
        />
      </div>
    );
  }

  return (
    <div className="container mx-auto max-w-4xl space-y-6 p-6">
      <div className="flex items-center gap-3">
        <FlaskConical className="h-6 w-6 text-[var(--ods-blue-600)]" />
        <div>
          <h1 className="text-2xl font-semibold">Test UDP RAG</h1>
          <p className="text-muted-foreground text-sm">
            Query the knowledge base as yourself — results are filtered by your
            own permissions (FGA).
            {isAdmin && (
              <Badge
                variant="brand"
                className="ml-2"
              >
                Admin
              </Badge>
            )}
          </p>
        </div>
      </div>

      <Tabs
        value={tab}
        onValueChange={setTab}
      >
        <TabsList>
          <TabsTrigger value="search">
            <Search className="mr-1 h-4 w-4" /> Search
          </TabsTrigger>
          <TabsTrigger value="ask">
            <Sparkles className="mr-1 h-4 w-4" /> Ask
          </TabsTrigger>
          <TabsTrigger value="playground">
            <Wand2 className="mr-1 h-4 w-4" /> Prompt Playground
          </TabsTrigger>
          {isAdmin && (
            <>
              <TabsTrigger value="sources">
                <FileSearch className="mr-1 h-4 w-4" /> Sources
              </TabsTrigger>
              <TabsTrigger value="fga">
                <ShieldCheck className="mr-1 h-4 w-4" /> FGA Explorer
              </TabsTrigger>
              <TabsTrigger value="audit">
                <History className="mr-1 h-4 w-4" /> Audit
              </TabsTrigger>
              <TabsTrigger value="stats">
                <BarChart3 className="mr-1 h-4 w-4" /> Stats
              </TabsTrigger>
              <TabsTrigger value="eval">
                <LineChart className="mr-1 h-4 w-4" /> Eval
              </TabsTrigger>
            </>
          )}
        </TabsList>

        {/* ── Search ─────────────────────────────────────────────── */}
        <TabsContent
          value="search"
          className="space-y-4 pt-2"
        >
          <SkillSelector
            catalog={skillCatalog}
            collectionCatalog={collectionCatalog}
            selected={selectedSkillId}
            setSelected={setSelectedSkillId}
          />
          <QueryForm
            placeholder="Search the knowledge base… e.g. 'How do I set up VPN?'"
            cta="Search"
            query={query}
            setQuery={setQuery}
            k={k}
            setK={setK}
            showK={isAdmin}
            loading={loading}
            onSubmit={runSearch}
          />
          {error && tab === "search" && <ErrorCard message={error} />}
          {loading && tab === "search" && (
            <LoadingSpinner label="Querying the knowledge base…" />
          )}

          {isAdmin && search && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Retrieval metrics</CardTitle>
                <CardDescription>
                  FGA gating + latency (admin view)
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-4 text-sm">
                <Metric
                  label="Retrieved"
                  value={search.total_retrieved}
                />
                <Metric
                  label="Permitted"
                  value={search.total_permitted}
                />
                <Metric
                  label="FGA-filtered"
                  value={search.fga_filtered_count}
                />
                {search.total_ms != null && (
                  <Metric
                    label="Latency"
                    value={`${search.total_ms} ms`}
                  />
                )}
                {search.query_id && (
                  <Metric
                    label="Query ID"
                    value={search.query_id}
                    mono
                  />
                )}
              </CardContent>
            </Card>
          )}

          {search?.results?.length === 0 && (
            <EmptyState
              title="No results you can see"
              body="The knowledge base returned nothing your permissions allow. Try another query, or check your space access."
            />
          )}

          <SourceCards
            results={search?.results ?? []}
            isAdmin={isAdmin}
          />
        </TabsContent>

        {/* ── Ask (streamed) ─────────────────────────────────────── */}
        <TabsContent
          value="ask"
          className="space-y-4 pt-2"
        >
          <SkillSelector
            catalog={skillCatalog}
            collectionCatalog={collectionCatalog}
            selected={selectedSkillId}
            setSelected={setSelectedSkillId}
          />
          <QueryForm
            placeholder="Ask a question… the agent retrieves, synthesizes & cites."
            cta="Ask"
            query={query}
            setQuery={setQuery}
            k={k}
            setK={setK}
            showK={isAdmin}
            loading={askBusy}
            onSubmit={runAsk}
          />
          {askErr && <ErrorCard message={askErr} />}
          {askBusy && askParts.length === 0 && (
            <LoadingSpinner label="Synthesizing an answer…" />
          )}
          {askParts.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Answer
                  {askBusy && (
                    <span className="text-muted-foreground ml-2 animate-pulse text-xs">
                      streaming…
                    </span>
                  )}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {askParts.map((part, idx) => renderPart(part, idx, isAdmin))}
              </CardContent>
            </Card>
          )}
        </TabsContent>

        {/* ── Prompt Playground (all users) ──────────────────────── */}
        <TabsContent
          value="playground"
          className="space-y-4 pt-2"
        >
          <PlaygroundPanel
            query={query}
            setQuery={setQuery}
            k={k}
            setK={setK}
            showK={isAdmin}
            catalog={skillCatalog}
            collectionCatalog={collectionCatalog}
            selectedSkillId={selectedSkillId}
            setSelectedSkillId={setSelectedSkillId}
          />
        </TabsContent>

        {/* ── Admin tabs ─────────────────────────────────────────── */}
        {isAdmin && (
          <>
            <TabsContent
              value="sources"
              className="space-y-4 pt-2"
            >
              <SourcesPanel defaultQueryId={inspectQueryId || lastQueryId} />
            </TabsContent>
            <TabsContent
              value="fga"
              className="space-y-4 pt-2"
            >
              <FgaPanel />
            </TabsContent>
            <TabsContent
              value="audit"
              className="space-y-4 pt-2"
            >
              <AuditPanel
                onInspect={(id) => {
                  setInspectQueryId(id);
                  setTab("sources");
                }}
              />
            </TabsContent>
            <TabsContent
              value="stats"
              className="space-y-4 pt-2"
            >
              <StatsPanel />
            </TabsContent>
            <TabsContent
              value="eval"
              className="space-y-4 pt-2"
            >
              <EvalResultsTab />
            </TabsContent>
          </>
        )}
      </Tabs>
    </div>
  );
}

// Admin chunk inspector: time-travel into the exact chunks + FGA decisions
// behind a past query (get_answer_sources / rag_query_sources).
function SourcesPanel({ defaultQueryId }: { defaultQueryId: string }) {
  const [queryId, setQueryId] = React.useState(defaultQueryId);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [sources, setSources] = React.useState<RagSource[] | null>(null);

  // Keep the input in sync when a new query runs in the Search/Ask tabs.
  React.useEffect(() => {
    if (defaultQueryId) setQueryId(defaultQueryId);
  }, [defaultQueryId]);

  async function load(e?: React.FormEvent) {
    e?.preventDefault();
    if (!queryId.trim()) return;
    setLoading(true);
    setError(null);
    setSources(null);
    try {
      const r = await fetch(`${RAG_BASE}/sources`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query_id: queryId.trim() }),
      });
      if (!r.ok) {
        throw new Error(`${r.status}: ${(await r.text()).slice(0, 300)}`);
      }
      const data: RagSourcesResponse = await r.json();
      setSources(data.sources ?? []);
    } catch (err: any) {
      setError(err?.message ?? "Request failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-muted-foreground text-sm">
        Inspect the exact chunks, scores, and FGA allow/deny decisions behind a
        past query. Run a Search or Ask first to auto-fill its Query ID.
      </p>
      <form
        onSubmit={load}
        className="flex flex-col gap-3 sm:flex-row"
      >
        <Input
          value={queryId}
          onChange={(e) => setQueryId(e.target.value)}
          placeholder="Query ID (UUID)"
          className="flex-1 font-mono text-xs"
        />
        <Button
          type="submit"
          disabled={loading || !queryId.trim()}
        >
          {loading ? "Loading…" : "Load sources"}
        </Button>
      </form>

      {error && <ErrorCard message={error} />}
      {loading && <LoadingSpinner label="Loading chunk audit…" />}

      {sources?.length === 0 && (
        <EmptyState
          title="No sources found"
          body="No chunk audit rows exist for that Query ID."
        />
      )}

      <div className="space-y-2">
        {sources?.map((s, i) => (
          <Collapsible key={i}>
            <Card>
              <CollapsibleTrigger className="w-full text-left">
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <span className="text-muted-foreground">
                      #{s.rank ?? i + 1}
                    </span>
                    {s.content_url ? (
                      <a
                        href={s.content_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="hover:underline"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {s.title || s.content_url}
                      </a>
                    ) : (
                      <span>{s.title || "(untitled)"}</span>
                    )}
                    <Badge variant={s.fga_permitted ? "info" : "destructive"}>
                      {s.fga_permitted ? "✓ permitted" : "✕ blocked"}
                    </Badge>
                  </CardTitle>
                  <CardDescription className="flex flex-wrap gap-x-3 gap-y-1 text-xs">
                    {s.source_system && <span>{s.source_system}</span>}
                    {s.space_key && <span>space: {s.space_key}</span>}
                    {s.bm25_score != null && (
                      <span>BM25 {num(s.bm25_score, 2)}</span>
                    )}
                    {s.ann_score != null && (
                      <span>kNN {num(s.ann_score, 3)}</span>
                    )}
                    {s.combined_score != null && (
                      <span>RRF {num(s.combined_score, 4)}</span>
                    )}
                  </CardDescription>
                </CardHeader>
              </CollapsibleTrigger>
              <CollapsibleContent>
                <CardContent className="space-y-2">
                  {s.chunk_text && (
                    <p className="text-muted-foreground text-sm whitespace-pre-wrap">
                      {s.chunk_text}
                    </p>
                  )}
                  {s.s3_key && (
                    <div className="text-muted-foreground font-mono text-xs">
                      s3: {s.s3_key}
                    </div>
                  )}
                </CardContent>
              </CollapsibleContent>
            </Card>
          </Collapsible>
        ))}
      </div>
    </div>
  );
}

// Admin: FGA permission explorer — access check + tuple browser.
function FgaPanel() {
  const [subject, setSubject] = React.useState("");
  const [object, setObject] = React.useState("");
  const [relation, setRelation] = React.useState("can_read");
  const [checkLoading, setCheckLoading] = React.useState(false);
  const [checkError, setCheckError] = React.useState<string | null>(null);
  const [checkResult, setCheckResult] = React.useState<{
    allowed: boolean;
  } | null>(null);

  const [fObject, setFObject] = React.useState("");
  const [fUser, setFUser] = React.useState("");
  const [fRelation, setFRelation] = React.useState("");
  const [tuplesLoading, setTuplesLoading] = React.useState(false);
  const [tuplesError, setTuplesError] = React.useState<string | null>(null);
  const [tuples, setTuples] = React.useState<FgaTuple[] | null>(null);

  async function check(e?: React.FormEvent) {
    e?.preventDefault();
    if (!subject.trim() || !object.trim()) return;
    setCheckLoading(true);
    setCheckError(null);
    setCheckResult(null);
    try {
      const r = await fetch(`${RAG_BASE}/fga-check`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ subject, object, relation }),
      });
      if (!r.ok)
        throw new Error(`${r.status}: ${(await r.text()).slice(0, 300)}`);
      setCheckResult(await r.json());
    } catch (err: any) {
      setCheckError(err?.message ?? "Request failed");
    } finally {
      setCheckLoading(false);
    }
  }

  async function browse(e?: React.FormEvent) {
    e?.preventDefault();
    setTuplesLoading(true);
    setTuplesError(null);
    setTuples(null);
    try {
      const r = await fetch(`${RAG_BASE}/fga-tuples`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          object: fObject,
          user: fUser,
          relation: fRelation,
        }),
      });
      if (!r.ok)
        throw new Error(`${r.status}: ${(await r.text()).slice(0, 300)}`);
      const data = await r.json();
      setTuples(data.tuples ?? []);
    } catch (err: any) {
      setTuplesError(err?.message ?? "Request failed");
    } finally {
      setTuplesLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Access check</CardTitle>
          <CardDescription>
            Does a subject have a relation on an object in FGA?
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <form
            onSubmit={check}
            className="flex flex-col gap-2 sm:flex-row"
          >
            <Input
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="user:<okta_uuid> or uuid"
              className="flex-1 font-mono text-xs"
            />
            <Input
              value={relation}
              onChange={(e) => setRelation(e.target.value)}
              placeholder="relation"
              className="w-32 font-mono text-xs"
            />
            <Input
              value={object}
              onChange={(e) => setObject(e.target.value)}
              placeholder="space:confluence-ENG"
              className="flex-1 font-mono text-xs"
            />
            <Button
              type="submit"
              disabled={checkLoading || !subject.trim() || !object.trim()}
            >
              {checkLoading ? "…" : "Check"}
            </Button>
          </form>
          {checkError && <ErrorCard message={checkError} />}
          {checkResult && (
            <Badge variant={checkResult.allowed ? "info" : "destructive"}>
              {checkResult.allowed ? "✓ allowed" : "✕ denied"}
            </Badge>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Tuple browser</CardTitle>
          <CardDescription>
            Filter by object (server-side) or user/relation (substring).
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <form
            onSubmit={browse}
            className="flex flex-col gap-2 sm:flex-row"
          >
            <Input
              value={fObject}
              onChange={(e) => setFObject(e.target.value)}
              placeholder="object (e.g. space:confluence-ENG)"
              className="flex-1 font-mono text-xs"
            />
            <Input
              value={fUser}
              onChange={(e) => setFUser(e.target.value)}
              placeholder="user filter"
              className="w-32 font-mono text-xs"
            />
            <Input
              value={fRelation}
              onChange={(e) => setFRelation(e.target.value)}
              placeholder="relation filter"
              className="w-32 font-mono text-xs"
            />
            <Button
              type="submit"
              disabled={tuplesLoading}
            >
              {tuplesLoading ? "…" : "Browse"}
            </Button>
          </form>
          {tuplesError && <ErrorCard message={tuplesError} />}
          {tuplesLoading && <LoadingSpinner label="Reading FGA tuples…" />}
          {tuples && tuples.length === 0 && (
            <p className="text-muted-foreground text-sm">No tuples matched.</p>
          )}
          {tuples && tuples.length > 0 && (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>User</TableHead>
                    <TableHead>Relation</TableHead>
                    <TableHead>Object</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {tuples.map((t, i) => (
                    <TableRow key={i}>
                      <TableCell className="font-mono text-xs">
                        {t.user}
                      </TableCell>
                      <TableCell className="font-mono text-xs">
                        {t.relation}
                      </TableCell>
                      <TableCell className="font-mono text-xs">
                        {t.object}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              <p className="text-muted-foreground text-xs">
                {tuples.length} tuple(s)
              </p>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

// Admin: recent query audit trail (all users); drill into chunks via onInspect.
function AuditPanel({ onInspect }: { onInspect: (queryId: string) => void }) {
  const [limit, setLimit] = React.useState(20);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [rows, setRows] = React.useState<AuditRow[] | null>(null);

  const load = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const r = await fetch(`${RAG_BASE}/audit?limit=${limit}`);
      if (!r.ok)
        throw new Error(`${r.status}: ${(await r.text()).slice(0, 300)}`);
      const data = await r.json();
      setRows(data.queries ?? []);
    } catch (err: any) {
      setError(err?.message ?? "Request failed");
    } finally {
      setLoading(false);
    }
  }, [limit]);

  React.useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <p className="text-muted-foreground flex-1 text-sm">
          Most recent queries across all users. Use “Sources” to inspect a
          query’s chunks.
        </p>
        <Input
          type="number"
          min={1}
          max={100}
          value={limit}
          onChange={(e) => setLimit(Number(e.target.value) || 20)}
          className="w-20"
        />
        <Button
          size="sm"
          onClick={() => load()}
          disabled={loading}
        >
          {loading ? "…" : "Refresh"}
        </Button>
      </div>
      {error && <ErrorCard message={error} />}
      {loading && <LoadingSpinner label="Loading audit trail…" />}
      {rows && rows.length === 0 && (
        <EmptyState
          title="No queries yet"
          body="No rows in rag_queries."
        />
      )}
      {rows && rows.length > 0 && (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>When</TableHead>
              <TableHead>User</TableHead>
              <TableHead>Query</TableHead>
              <TableHead className="text-right">Permitted</TableHead>
              <TableHead className="text-right">Blocked</TableHead>
              <TableHead className="text-right">ms</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((q) => {
              const before = q.chunks_before_fga ?? 0;
              const after = q.chunks_after_fga ?? 0;
              return (
                <TableRow key={q.id}>
                  <TableCell className="text-xs whitespace-nowrap">
                    {fmtTime(q.created_at)}
                  </TableCell>
                  <TableCell className="font-mono text-xs">
                    {q.user_id}
                  </TableCell>
                  <TableCell className="max-w-[18rem] truncate">
                    {q.query_text}
                  </TableCell>
                  <TableCell className="text-right">{after}</TableCell>
                  <TableCell className="text-right">
                    {Math.max(0, before - after)}
                  </TableCell>
                  <TableCell className="text-right">
                    {q.total_latency_ms ?? "—"}
                  </TableCell>
                  <TableCell>
                    {q.id && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => onInspect(q.id!)}
                      >
                        Sources
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
    </div>
  );
}

// Admin: ingestion overview — per-source doc counts + per-index chunk counts.
function StatsPanel() {
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [stats, setStats] = React.useState<StatsResponse | null>(null);

  const load = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const r = await fetch(`${RAG_BASE}/stats`);
      if (!r.ok)
        throw new Error(`${r.status}: ${(await r.text()).slice(0, 300)}`);
      setStats(await r.json());
    } catch (err: any) {
      setError(err?.message ?? "Request failed");
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <p className="text-muted-foreground flex-1 text-sm">
          Ingestion overview — document counts by source and chunk counts by
          index.
        </p>
        <Button
          size="sm"
          onClick={() => load()}
          disabled={loading}
        >
          {loading ? "…" : "Refresh"}
        </Button>
      </div>
      {error && <ErrorCard message={error} />}
      {loading && <LoadingSpinner label="Loading stats…" />}

      {stats?.totals && (
        <Card>
          <CardContent className="flex flex-wrap gap-4 py-4 text-sm">
            {Object.entries(stats.totals).map(([key, val]) => (
              <Metric
                key={key}
                label={key}
                value={val ?? "—"}
              />
            ))}
          </CardContent>
        </Card>
      )}

      {stats?.sources && stats.sources.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Sources (PostgreSQL)</CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Source</TableHead>
                  <TableHead className="text-right">Items</TableHead>
                  <TableHead className="text-right">Ingested</TableHead>
                  <TableHead>Last sync</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {stats.sources.map((s) => (
                  <TableRow key={s.source_system}>
                    <TableCell>{s.source_system}</TableCell>
                    <TableCell className="text-right">{s.items ?? 0}</TableCell>
                    <TableCell className="text-right">
                      {s.ingested ?? 0}
                    </TableCell>
                    <TableCell className="text-xs">
                      {fmtTime(s.last_synced_at)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {stats?.indices && stats.indices.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Indices (OpenSearch)</CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Source</TableHead>
                  <TableHead>Index</TableHead>
                  <TableHead className="text-right">Chunks</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {stats.indices.map((idx) => (
                  <TableRow key={idx.index}>
                    <TableCell>{idx.source_system}</TableCell>
                    <TableCell className="font-mono text-xs">
                      {idx.index}
                    </TableCell>
                    <TableCell className="text-right">
                      {idx.chunks ?? "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function fmtTime(iso?: string): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso : d.toLocaleString();
}

// Reads the SSE stream from /api/rag/ask-stream, calling onToken per token and
// onUi per backend-driven component frame (AG-UI). onUi is optional — callers that
// only want text (e.g. the Playground) omit it and ui frames are ignored.
// Resolves with the query_id from the final `done` frame (may be null).
async function streamAsk(
  payload: Record<string, unknown>,
  onToken: (t: string) => void,
  onUi?: (component: string, props: unknown) => void,
  skillId?: string | null,
): Promise<{ queryId?: string }> {
  const r = await fetch(`${RAG_BASE}/ask-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(skillId ? { "x-skill-name": skillId } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!r.ok || !r.body) {
    throw new Error(`${r.status}: ${(await r.text()).slice(0, 300)}`);
  }
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  let queryId: string | undefined;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx: number;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const frame = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      const line = frame.split("\n").find((l) => l.startsWith("data:"));
      if (!line) continue;
      let evt: any;
      try {
        evt = JSON.parse(line.slice(5).trim());
      } catch {
        continue;
      }
      if (evt.type === "token") onToken(evt.text || "");
      else if (evt.type === "ui") onUi?.(evt.component, evt.props);
      else if (evt.type === "done") queryId = evt.query_id || undefined;
      else if (evt.type === "error")
        throw new Error(evt.message || "stream error");
    }
  }
  return { queryId };
}

// Prompt Playground (all test users): save/load named system prompts and run a
// query with one — answer streams in. Prompts are guardrail-checked on save.
function PlaygroundPanel({
  query,
  setQuery,
  k,
  setK,
  showK,
  catalog,
  collectionCatalog,
  selectedSkillId,
  setSelectedSkillId,
}: {
  query: string;
  setQuery: (v: string) => void;
  k: number;
  setK: (v: number) => void;
  showK: boolean;
  catalog: UdpSkill[];
  collectionCatalog: RagCollection[];
  selectedSkillId: string | null;
  setSelectedSkillId: (v: string | null) => void;
}) {
  interface SavedPrompt {
    prompt_name: string;
    prompt_body: string;
  }
  const [prompts, setPrompts] = React.useState<SavedPrompt[]>([]);
  const [promptName, setPromptName] = React.useState("");
  const [promptBody, setPromptBody] = React.useState("");
  const [saveMsg, setSaveMsg] = React.useState<string | null>(null);
  const [runText, setRunText] = React.useState("");
  const [runBusy, setRunBusy] = React.useState(false);
  const [runErr, setRunErr] = React.useState<string | null>(null);

  const loadPrompts = React.useCallback(async () => {
    try {
      const r = await fetch(`${RAG_BASE}/prompts`);
      if (!r.ok) return;
      const data = await r.json();
      setPrompts(data.prompts ?? []);
    } catch {
      /* non-fatal */
    }
  }, []);

  React.useEffect(() => {
    loadPrompts();
  }, [loadPrompts]);

  function selectPrompt(name: string) {
    const p = prompts.find((x) => x.prompt_name === name);
    if (p) {
      setPromptName(p.prompt_name);
      setPromptBody(p.prompt_body);
    }
  }

  async function save() {
    if (!promptName.trim() || !promptBody.trim()) return;
    setSaveMsg(null);
    try {
      const r = await fetch(`${RAG_BASE}/prompts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: promptName.trim(), body: promptBody }),
      });
      const data = await r.json();
      if (!r.ok || data.ok === false) {
        setSaveMsg(
          `Rejected: ${data.reason || (await r.text())}`.slice(0, 300),
        );
        return;
      }
      setSaveMsg("Saved ✓");
      loadPrompts();
    } catch (err: any) {
      setSaveMsg(err?.message ?? "Save failed");
    }
  }

  async function del() {
    if (!promptName.trim()) return;
    setSaveMsg(null);
    try {
      await fetch(
        `${RAG_BASE}/prompts?name=${encodeURIComponent(promptName.trim())}`,
        {
          method: "DELETE",
        },
      );
      setPromptName("");
      setPromptBody("");
      setSaveMsg("Deleted");
      loadPrompts();
    } catch (err: any) {
      setSaveMsg(err?.message ?? "Delete failed");
    }
  }

  async function run(e?: React.FormEvent) {
    e?.preventDefault();
    if (!query.trim()) return;
    setRunBusy(true);
    setRunErr(null);
    setRunText("");
    try {
      await streamAsk(
        {
          query,
          k,
          collection_ids: null,
          system_prompt: promptBody || undefined,
          prompt_name: promptName || undefined,
        },
        (t) => setRunText((prev) => prev + t),
        undefined,
        selectedSkillId,
      );
    } catch (err: any) {
      setRunErr(err?.message ?? "Request failed");
    } finally {
      setRunBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-muted-foreground text-sm">
        Craft a custom system prompt, save it, and run a query with it. Prompts
        are checked by the safety guardrail on save and at run time.
      </p>

      <SkillSelector
        catalog={catalog}
        collectionCatalog={collectionCatalog}
        selected={selectedSkillId}
        setSelected={setSelectedSkillId}
      />

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Prompt</CardTitle>
          <CardDescription>
            Load a saved prompt or write a new one.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-col gap-2 sm:flex-row">
            {prompts.length > 0 && (
              <Select onValueChange={selectPrompt}>
                <SelectTrigger className="sm:w-64">
                  <SelectValue placeholder="Load saved prompt…" />
                </SelectTrigger>
                <SelectContent>
                  {prompts.map((p) => (
                    <SelectItem
                      key={p.prompt_name}
                      value={p.prompt_name}
                    >
                      {p.prompt_name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            <Input
              value={promptName}
              onChange={(e) => setPromptName(e.target.value)}
              placeholder="Prompt name"
              className="flex-1"
            />
          </div>
          <Textarea
            value={promptBody}
            onChange={(e) => setPromptBody(e.target.value)}
            placeholder="System prompt instructions…"
            className="min-h-[180px] font-mono text-xs"
          />
          <div className="flex items-center gap-2">
            <Button
              type="button"
              onClick={save}
              disabled={!promptName.trim() || !promptBody.trim()}
            >
              Save
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={del}
              disabled={!promptName.trim()}
            >
              Delete
            </Button>
            {saveMsg && (
              <span className="text-muted-foreground text-xs">{saveMsg}</span>
            )}
          </div>
        </CardContent>
      </Card>

      <form
        onSubmit={run}
        className="flex flex-col gap-3 sm:flex-row"
      >
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Ask a question with this prompt…"
          className="flex-1"
        />
        {showK && (
          <Input
            type="number"
            min={1}
            max={20}
            value={k}
            onChange={(e) => setK(Number(e.target.value) || 5)}
            className="w-24"
            title="Number of chunks (k)"
          />
        )}
        <Button
          type="submit"
          disabled={runBusy || !query.trim()}
        >
          {runBusy ? "Working…" : "Run"}
        </Button>
      </form>

      {runErr && <ErrorCard message={runErr} />}
      {runBusy && !runText && <LoadingSpinner label="Synthesizing…" />}
      {runText && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">
              Answer
              {runBusy && (
                <span className="text-muted-foreground ml-2 animate-pulse text-xs">
                  streaming…
                </span>
              )}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <MarkdownText>{runText}</MarkdownText>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

// Skill picker shared by Search / Ask / Playground. Radio chips — a skill has
// exactly one pinned collection, so at most one can be selected. The selected
// skill's skill_id is forwarded as `x-skill-name`; none = search all collections.
function SkillSelector({
  catalog,
  collectionCatalog,
  selected,
  setSelected,
}: {
  catalog: UdpSkill[];
  collectionCatalog: RagCollection[];
  selected: string | null;
  setSelected: (v: string | null) => void;
}) {
  if (catalog.length === 0) return null;

  const collectionNames = new Map(collectionCatalog.map((c) => [c.id, c.name]));
  const toggle = (skillId: string) =>
    setSelected(selected === skillId ? null : skillId);

  return (
    <Card>
      <CardContent className="space-y-2 py-3">
        <div className="flex items-center justify-between gap-2">
          <span className="text-muted-foreground text-xs font-medium">
            Coworker Skill (UDP RAG)
            {selected === null ? " — searching all collections" : ""}
          </span>
          {selected !== null && (
            <Button
              type="button"
              variant="outline"
              className="h-7 px-2 text-xs"
              onClick={() => setSelected(null)}
            >
              Clear
            </Button>
          )}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {catalog.map((s) => {
            const active = selected === s.skill_id;
            const collectionName = s.collection_id
              ? collectionNames.get(s.collection_id)
              : undefined;
            return (
              <button
                key={s.skill_id}
                type="button"
                onClick={() => toggle(s.skill_id)}
                title={s.skill_description ?? s.skill_id}
                className={
                  active
                    ? "rounded-md border border-[var(--ods-blue-400)] bg-[var(--ods-blue-50)] px-2 py-1 text-xs font-medium text-[var(--ods-blue-700)]"
                    : "text-muted-foreground hover:text-foreground rounded-md border border-dashed px-2 py-1 text-xs hover:border-solid"
                }
              >
                {active ? "✓ " : "+ "}
                {s.skill_name}
                {collectionName && (
                  <span className="ml-1 opacity-60">→ {collectionName}</span>
                )}
                {s.status && s.status !== "active" && (
                  <span className="ml-1 opacity-60">
                    ({getSkillStatusLabel(getSkillStatus(s))})
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

function QueryForm({
  placeholder,
  cta,
  query,
  setQuery,
  k,
  setK,
  showK,
  loading,
  onSubmit,
}: {
  placeholder: string;
  cta: string;
  query: string;
  setQuery: (v: string) => void;
  k: number;
  setK: (v: number) => void;
  showK: boolean;
  loading: boolean;
  onSubmit: (e?: React.FormEvent) => void;
}) {
  return (
    <form
      onSubmit={onSubmit}
      className="flex flex-col gap-3 sm:flex-row"
    >
      <Input
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder={placeholder}
        className="flex-1"
      />
      {showK && (
        <Input
          type="number"
          min={1}
          max={20}
          value={k}
          onChange={(e) => setK(Number(e.target.value) || 5)}
          className="w-24"
          title="Number of results / chunks (k)"
        />
      )}
      <Button
        type="submit"
        disabled={loading || !query.trim()}
      >
        {loading ? "Working…" : cta}
      </Button>
    </form>
  );
}

function num(v: number, digits: number): string {
  return typeof v === "number" ? v.toFixed(digits) : String(v);
}

function Metric({
  label,
  value,
  mono,
}: {
  label: string;
  value: React.ReactNode;
  mono?: boolean;
}) {
  return (
    <div>
      <div className="text-muted-foreground text-xs">{label}</div>
      <div className={mono ? "font-mono text-xs" : "font-medium"}>
        {value ?? "—"}
      </div>
    </div>
  );
}

function ErrorCard({ message }: { message: string }) {
  return (
    <Card className="border-destructive">
      <CardContent className="text-destructive py-4 text-sm">
        {message}
      </CardContent>
    </Card>
  );
}

function EmptyState({ title, body }: { title: string; body: string }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
      </CardHeader>
      <CardContent className="text-muted-foreground text-sm">
        {body}
      </CardContent>
    </Card>
  );
}
