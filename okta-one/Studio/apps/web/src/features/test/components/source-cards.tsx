import React from "react";

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

// Shapes mirror the RAG MCP search_knowledge_base / ask-stream ui frame output.
export interface RagScores {
  bm25?: number;
  ann?: number;
  rrf?: number;
}
export interface RagResult {
  rank: number;
  title?: string;
  uri?: string;
  text?: string;
  source_system?: string;
  space_key?: string;
  scores?: RagScores;
}

// Read-only source cards, shared by the Search tab and the Ask answer (AG-UI
// inline component). Scores are admin-only, matching the Search tab behavior.
export function SourceCards({
  results,
  isAdmin,
}: {
  results: RagResult[];
  isAdmin: boolean;
}): React.ReactNode {
  return (
    <div className="space-y-3">
      {results.map((res) => (
        <Card key={res.rank}>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">
              {res.uri ? (
                <a
                  href={res.uri}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="hover:underline"
                >
                  {res.title || res.uri}
                </a>
              ) : (
                res.title || "(untitled)"
              )}
            </CardTitle>
            <CardDescription className="flex flex-wrap gap-x-3 gap-y-1">
              {res.source_system && <span>{res.source_system}</span>}
              {res.space_key && <span>space: {res.space_key}</span>}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {res.text && (
              <p className="text-muted-foreground line-clamp-4 text-sm">
                {res.text}
              </p>
            )}
            {isAdmin && res.scores && (
              <div className="text-muted-foreground flex gap-3 text-xs">
                {res.scores.bm25 != null && (
                  <span>BM25 {res.scores.bm25.toFixed(2)}</span>
                )}
                {res.scores.ann != null && (
                  <span>kNN {res.scores.ann.toFixed(3)}</span>
                )}
                {res.scores.rrf != null && (
                  <span>RRF {res.scores.rrf.toFixed(3)}</span>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
