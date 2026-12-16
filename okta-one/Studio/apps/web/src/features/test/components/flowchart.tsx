"use client";

import React from "react";

// Renders a Mermaid flowchart from raw syntax emitted by the RAG backend (AG-UI
// `flowchart` frame). Mermaid is imported lazily so it stays out of the initial
// bundle, and rendering is imperative (framework-agnostic — fine on React 19).
// Invalid syntax fails gracefully: we show nothing but keep the raw source in a
// <details> for debugging, never crashing the answer.
export function Flowchart({ mermaid }: { mermaid: string }): React.ReactNode {
  const rawId = React.useId();
  const id = React.useMemo(
    () => `mmd-${rawId.replace(/[^a-zA-Z0-9]/g, "")}`,
    [rawId],
  );
  const [svg, setSvg] = React.useState<string>("");
  const [failed, setFailed] = React.useState(false);

  React.useEffect(() => {
    let cancelled = false;
    const code = (mermaid || "").trim();
    if (!code) {
      setSvg("");
      setFailed(false);
      return;
    }
    (async () => {
      try {
        const m = (await import("mermaid")).default;
        m.initialize({
          startOnLoad: false,
          theme: "neutral",
          securityLevel: "strict",
        });
        const { svg: out } = await m.render(id, code);
        if (!cancelled) {
          setSvg(out);
          setFailed(false);
        }
      } catch {
        if (!cancelled) {
          setSvg("");
          setFailed(true);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [mermaid, id]);

  if (failed) {
    return (
      <details className="bg-muted/30 text-muted-foreground rounded-md border p-2 text-xs">
        <summary className="cursor-pointer">
          Diagram unavailable — show source
        </summary>
        <pre className="mt-2 overflow-x-auto whitespace-pre-wrap">
          {mermaid}
        </pre>
      </details>
    );
  }
  if (!svg) return null;

  return (
    <div
      className="flowchart-svg bg-card overflow-x-auto rounded-md border p-3 [&_svg]:mx-auto [&_svg]:h-auto [&_svg]:max-w-full"
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}
