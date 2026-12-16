"use client";

import { UseFormReturn } from "react-hook-form";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Callout } from "@okta/odyssey-react-mui";
import {
  Loader2,
  Wrench,
  CheckCircle2,
  Database,
  ExternalLink,
} from "lucide-react";
import {
  type AvailableTool,
  ragKindForTool,
  type SkillFormValues,
} from "./types";
import {
  CollectionSource,
  type UnifiedCollectionOption,
} from "@/features/collections/unified-collection";
import { toSafeNavigationUrl } from "@/lib/safe-navigation-url";

interface Props {
  form: UseFormReturn<SkillFormValues>;
  selectedToolIds: Set<string>;
  onToolsChange: (ids: Set<string>) => void;
  tools: AvailableTool[];
  loadingTools: boolean;
  collections: UnifiedCollectionOption[];
  collectionsLoading: boolean;
  /** Name of the skill this one was cloned from, if it was. Drives the notice below —
   * this section otherwise has no way to know the binding it renders was inherited
   * rather than chosen. */
  sourceSkillName?: string | null;
}

export function ToolsSection({
  form,
  selectedToolIds,
  onToolsChange,
  tools,
  loadingTools,
  collections: allCollections,
  collectionsLoading: loadingCollections,
  sourceSkillName,
}: Props) {
  const { setValue, watch } = form;
  const collectionId = watch("collection_id");

  // Sources whose MCP tool is currently selected — drives both the picker
  // visibility and the "clear binding when its tool is gone" rule.
  const selectedSources = (
    toolIds: Iterable<string>,
  ): Set<CollectionSource> => {
    const out = new Set<CollectionSource>();
    for (const id of toolIds) {
      const tool = tools.find((t) => t.id === id);
      const kind = tool && ragKindForTool(tool);
      if (kind) out.add(kind.source);
    }
    return out;
  };

  const activeSources = selectedSources(selectedToolIds);
  const ragToolSelected = activeSources.size > 0;

  const filteredCollections = allCollections.filter((c) =>
    activeSources.has(c.source),
  );

  const selectedCollection =
    allCollections.find((c) => c.id === collectionId) ?? null;

  const toggleTool = (id: string) => {
    const next = new Set(selectedToolIds);
    if (next.has(id)) next.delete(id);
    else next.add(id);

    const currentSource = watch("collection_source");
    const nextSources = selectedSources(next);
    if (currentSource && !nextSources.has(currentSource as CollectionSource)) {
      setValue("collection_id", "");
      setValue("collection_source", "");
    }
    onToolsChange(next);
  };

  if (loadingTools) {
    return (
      <div className="text-muted-foreground flex items-center justify-center gap-2 py-16">
        <Loader2 className="h-4 w-4 animate-spin" />
        <span className="text-sm">Loading tools...</span>
      </div>
    );
  }

  if (tools.length === 0) {
    return (
      <div className="text-muted-foreground flex flex-col items-center justify-center gap-2 py-16 text-sm">
        <Wrench className="h-8 w-8 opacity-40" />
        <p>No tools available in the database.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6 py-4">
      {/* Tool selection */}
      <div className="space-y-3">
        <div>
          <h3 className="text-sm font-semibold">Connect Tools</h3>
          <p className="text-muted-foreground mt-1 text-xs">
            Select the external systems this skill can call. Selecting a RAG
            tool reveals the matching Document Collection picker.
          </p>
        </div>

        <p className="text-muted-foreground text-xs">
          {selectedToolIds.size} of {tools.length} tools selected
        </p>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {tools.map((tool) => {
            const selected = selectedToolIds.has(tool.id);
            const ragKind = ragKindForTool(tool);
            return (
              <button
                key={tool.id}
                type="button"
                onClick={() => toggleTool(tool.id)}
                className={`focus-visible:ring-ring relative rounded-lg border p-4 text-left transition-all hover:shadow-sm focus-visible:ring-2 focus-visible:outline-none ${
                  selected
                    ? "border-primary bg-primary/5 shadow-sm"
                    : "border-border bg-card hover:border-muted-foreground/40"
                }`}
              >
                {selected && (
                  <CheckCircle2 className="text-primary absolute top-3 right-3 h-4 w-4" />
                )}
                <div className="flex items-start gap-3 pr-6">
                  <div className="bg-muted mt-0.5 rounded-md p-1.5">
                    {ragKind ? (
                      <Database className="h-4 w-4 text-blue-500" />
                    ) : (
                      <Wrench className="text-muted-foreground h-4 w-4" />
                    )}
                  </div>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{tool.name}</p>
                    {ragKind && (
                      <span className="text-[10px] font-medium text-blue-600">
                        {ragKind.label}
                      </span>
                    )}
                    {tool.mcpUrl && (
                      <p className="text-muted-foreground mt-0.5 truncate text-xs">
                        {tool.mcpUrl}
                      </p>
                    )}
                    {tool.toolNames && tool.toolNames.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {tool.toolNames.slice(0, 4).map((t) => (
                          <Badge
                            key={t}
                            variant="secondary"
                            className="px-1.5 py-0 text-[10px]"
                          >
                            {t}
                          </Badge>
                        ))}
                        {tool.toolNames.length > 4 && (
                          <Badge
                            variant="secondary"
                            className="px-1.5 py-0 text-[10px]"
                          >
                            +{tool.toolNames.length - 4} more
                          </Badge>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {ragToolSelected && (
        <div className="space-y-4 rounded-lg border border-blue-200 bg-blue-50/40 p-4">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 shrink-0 text-blue-600" />
            <h3 className="text-sm font-semibold text-blue-900">
              Document Collection
            </h3>
          </div>
          <p className="text-xs text-blue-700">
            Select the collection this skill should retrieve from.
          </p>

          {/* Disclosure only — cloning copies the source's live binding verbatim, and
              this section is already fully editable, so there is nothing more to build
              here than making that inheritance visible (RFD: Clone feature for Expert
              Agents, requirement #4). Gated on collectionId too: a clone of a
              tool-only skill with no RAG binding has nothing to disclose. */}
          {sourceSkillName && collectionId && (
            <Callout
              severity="info"
              text={
                `This draft is using the RAG/knowledge-base binding inherited from ` +
                `"${sourceSkillName}". Changes here only affect this draft — update ` +
                `the collection below to test against different data.`
              }
            />
          )}

          {loadingCollections ? (
            <div className="text-muted-foreground flex items-center gap-2 text-sm">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Loading collections...
            </div>
          ) : (
            <div className="space-y-1.5">
              <Label>Collection Name</Label>
              <Select
                key={collectionId ?? "empty"}
                value={collectionId ?? ""}
                onValueChange={(v) => {
                  const picked = allCollections.find((c) => c.id === v);
                  setValue("collection_id", v);
                  setValue("collection_source", picked?.source ?? "");
                }}
              >
                <SelectTrigger className="bg-white">
                  <SelectValue placeholder="Select a document collection..." />
                </SelectTrigger>
                <SelectContent>
                  {filteredCollections.map((c) => (
                    <SelectItem
                      key={c.id}
                      value={c.id}
                    >
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}

          {/* Document details for selected collection */}
          {selectedCollection &&
            selectedCollection.details &&
            selectedCollection.details.length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-medium text-blue-800">
                  {selectedCollection.details.length} data source
                  {selectedCollection.details.length !== 1 ? "s" : ""} in this
                  collection
                </p>
                <div className="max-h-52 divide-y divide-blue-50 overflow-y-auto rounded-md border border-blue-100 bg-white">
                  {selectedCollection.details.map((doc) => {
                    const safeDatasourceUrl = toSafeNavigationUrl(
                      doc.datasource_url,
                    );

                    return (
                      <div
                        key={doc.id}
                        className="flex items-start justify-between gap-3 px-3 py-2.5"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-xs font-medium">
                            {doc.datasource_name || "Unnamed source"}
                          </p>
                          {doc.datasource_type && (
                            <span className="text-muted-foreground text-[10px]">
                              {doc.datasource_type}
                            </span>
                          )}
                        </div>
                        {safeDatasourceUrl && (
                          <a
                            href={safeDatasourceUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="flex shrink-0 items-center gap-0.5 text-xs text-blue-600 hover:text-blue-800"
                            title={safeDatasourceUrl}
                          >
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

          {selectedCollection &&
            (!selectedCollection.details ||
              selectedCollection.details.length === 0) && (
              <p className="text-muted-foreground text-xs italic">
                No documents found in this collection.
              </p>
            )}
        </div>
      )}
    </div>
  );
}
