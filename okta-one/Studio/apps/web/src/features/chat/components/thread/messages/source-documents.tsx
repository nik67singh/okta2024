import { FileText } from "lucide-react";
import {
  HoverCard,
  HoverCardContent,
  HoverCardTrigger,
} from "@/components/ui/hover-card";
import { toSafeNavigationUrl } from "@/lib/safe-navigation-url";

export interface SourceDocument {
  uri: string;
  title: string;
}

interface SourceDocumentsProps {
  sourceDocs: SourceDocument[];
}

export function SourceDocuments({ sourceDocs }: SourceDocumentsProps) {
  const safeDocs = sourceDocs
    .map((doc) => {
      const safeUrl = toSafeNavigationUrl(doc.uri);
      if (!safeUrl) return null;
      return { ...doc, safeUrl };
    })
    .filter((doc): doc is SourceDocument & { safeUrl: string } => doc !== null);

  if (safeDocs.length === 0) {
    return null;
  }

  const label =
    safeDocs.length === 1 ? "1 source" : `${safeDocs.length} sources`;

  return (
    <div className="mt-3 flex items-center gap-1.5 text-xs">
      <FileText className="text-muted-foreground h-3.5 w-3.5" />
      <span className="text-muted-foreground">Referenced from</span>
      <HoverCard
        openDelay={100}
        closeDelay={100}
      >
        <HoverCardTrigger asChild>
          <button
            type="button"
            className="text-foreground cursor-pointer underline decoration-dotted underline-offset-2"
          >
            {label}
          </button>
        </HoverCardTrigger>
        <HoverCardContent className="w-auto max-w-sm p-3">
          <div className="flex flex-col gap-1.5">
            {safeDocs.map((doc, index) => (
              <a
                key={doc.uri || index}
                href={doc.safeUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="text-sm underline underline-offset-2"
              >
                {doc.title}
              </a>
            ))}
          </div>
        </HoverCardContent>
      </HoverCard>
    </div>
  );
}
