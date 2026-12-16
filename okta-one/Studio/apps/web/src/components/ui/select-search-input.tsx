import { Search } from "lucide-react";

interface SelectSearchInputProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}

// Search box meant to sit at the top of a <SelectContent>. Radix's Select
// treats keystrokes on its content as type-ahead item navigation, so this
// stops propagation on keydown to let normal text editing (arrow keys,
// backspace, etc.) work inside the input instead.
export function SelectSearchInput({
  value,
  onChange,
  placeholder = "Search…",
}: SelectSearchInputProps) {
  return (
    <div className="px-2 pt-1.5 pb-1">
      <div className="relative">
        <Search
          aria-hidden="true"
          className="text-muted-foreground absolute top-1/2 left-2 h-3.5 w-3.5 -translate-y-1/2"
        />
        <input
          type="search"
          aria-label={placeholder}
          className="border-input bg-background w-full rounded-md border py-1 pr-2 pl-7 text-sm outline-none"
          placeholder={placeholder}
          onKeyDown={(e) => e.stopPropagation()}
          onChange={(e) => onChange(e.target.value)}
          value={value}
        />
      </div>
    </div>
  );
}
