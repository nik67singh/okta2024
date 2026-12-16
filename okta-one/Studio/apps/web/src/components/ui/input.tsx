import * as React from "react";

import { cn } from "@/lib/utils";

type InputProps = React.ComponentProps<"input"> & {
  error?: React.ReactNode;
  errorId?: string;
};

function Input({
  className,
  type,
  error,
  errorId,
  id,
  "aria-describedby": ariaDescribedBy,
  "aria-invalid": ariaInvalid,
  ...props
}: InputProps) {
  const generatedId = React.useId();
  const hasError = Boolean(error);
  const resolvedErrorId = errorId ?? `${id ?? generatedId}-error`;
  const describedBy = [ariaDescribedBy, hasError ? resolvedErrorId : undefined]
    .filter(Boolean)
    .join(" ");

  return (
    <>
      <input
        id={id}
        type={type}
        data-slot="input"
        aria-invalid={hasError ? true : ariaInvalid}
        aria-describedby={describedBy || undefined}
        className={cn(
          "file:text-foreground placeholder:text-muted-foreground selection:bg-primary selection:text-primary-foreground dark:bg-input/30 border-input flex h-9 w-full min-w-0 rounded-md border bg-transparent px-3 py-1 text-base shadow-xs transition-[color,box-shadow] outline-none file:inline-flex file:h-7 file:border-0 file:bg-transparent file:text-sm file:font-medium disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50 md:text-sm",
          "focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:ring-[3px]",
          "aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive",
          className,
        )}
        {...props}
      />
      {hasError && (
        <p
          id={resolvedErrorId}
          className="text-destructive text-xs"
        >
          {error}
        </p>
      )}
    </>
  );
}

export { Input };
