import { cn } from "@/lib/utils";

interface LoadingSpinnerProps {
  /** Label shown below the spinner */
  label?: string;
  /** Optional secondary text */
  description?: string;
  /** Size of the spinner: sm (20px), md (36px), lg (48px) */
  size?: "sm" | "md" | "lg";
  /** When true, renders as a full-page centered overlay */
  fullPage?: boolean;
  className?: string;
}

const sizeMap = {
  sm: "h-5 w-5 border-2",
  md: "h-9 w-9 border-[3px]",
  lg: "h-12 w-12 border-[3px]",
} as const;

/**
 * Odyssey-style circular progress spinner.
 * Uses the Odyssey primary blue color and indeterminate spin animation.
 */
export function LoadingSpinner({
  label,
  description,
  size = "md",
  fullPage = false,
  className,
}: LoadingSpinnerProps) {
  const spinner = (
    <div
      role="status"
      aria-label={label ?? "Loading"}
      className={cn(
        "flex flex-col items-center justify-center gap-3",
        fullPage && "min-h-[60vh]",
        !fullPage && "py-12",
        className,
      )}
    >
      <div
        className={cn(
          "animate-spin rounded-full border-[var(--ods-neutral-200)] border-t-[var(--ods-blue-500)]",
          sizeMap[size],
        )}
      />
      {label && (
        <p className="text-sm font-medium text-[var(--ods-neutral-700)]">
          {label}
        </p>
      )}
      {description && (
        <p className="max-w-xs text-center text-xs text-[var(--ods-neutral-500)]">
          {description}
        </p>
      )}
    </div>
  );

  return spinner;
}
