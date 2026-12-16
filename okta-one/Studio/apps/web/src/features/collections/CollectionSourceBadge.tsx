import { cn } from "@/lib/utils";
import { CollectionSource } from "./unified-collection";

interface Props {
  source: CollectionSource;
  className?: string;
}

export function CollectionSourceBadge({ source, className }: Props) {
  return (
    <span
      className={cn(
        "rounded px-1.5 py-0.5 text-[10px] font-medium",
        source === CollectionSource.UDP
          ? "bg-blue-50 text-blue-700"
          : "bg-slate-100 text-slate-700",
        className,
      )}
    >
      {source}
    </span>
  );
}
