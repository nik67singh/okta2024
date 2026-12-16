"use client";

import React from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import type { RagResult } from "@/features/test/components/source-cards";

// Lightweight, collapsed citation list for the Ask answer (replaces the inline
// source cards). De-duplicates by uri/title so repeated chunks from one doc
// collapse to a single entry.
export function AnswerSources({
  sources,
}: {
  sources: RagResult[];
}): React.ReactNode {
  const [open, setOpen] = React.useState(false);

  const unique = React.useMemo(() => {
    const seen = new Set<string>();
    const out: RagResult[] = [];
    for (const s of sources) {
      const key = s.uri || s.title || String(s.rank);
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(s);
    }
    return out;
  }, [sources]);

  if (unique.length === 0) return null;

  return (
    <Collapsible
      open={open}
      onOpenChange={setOpen}
    >
      <CollapsibleTrigger className="text-muted-foreground hover:text-foreground flex items-center gap-1 text-sm font-medium">
        {open ? (
          <ChevronDown className="h-4 w-4" />
        ) : (
          <ChevronRight className="h-4 w-4" />
        )}
        Sources ({unique.length})
      </CollapsibleTrigger>
      <CollapsibleContent>
        <ul className="mt-2 space-y-1 pl-5 text-sm">
          {unique.map((s, i) => (
            <li
              key={s.uri || i}
              className="list-disc"
            >
              {s.uri ? (
                <a
                  href={s.uri}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="hover:underline"
                >
                  {s.title || s.uri}
                </a>
              ) : (
                <span>{s.title || "(untitled)"}</span>
              )}
              {s.source_system && (
                <span className="text-muted-foreground ml-2 text-xs">
                  {s.source_system}
                </span>
              )}
            </li>
          ))}
        </ul>
      </CollapsibleContent>
    </Collapsible>
  );
}
