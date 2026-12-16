/**
 * Source selector component for FGA-based access control
 * Replaces the agent dropdown with source selection based on user permissions
 */

"use client";

import * as React from "react";
import { Check, ChevronsUpDown } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { FGASource } from "@/types/fga";

const EMPTY_SOURCES: FGASource[] = [];

interface SourceSelectorProps {
  value?: string;
  onValueChange?: (value: string) => void;
  placeholder?: string;
  className?: string;
  sources?: FGASource[]; // Allow passing sources as prop
  loading?: boolean; // Allow passing loading state as prop
  error?: string | null; // Allow passing error state as prop
}

export function SourceSelector({
  value,
  onValueChange,
  placeholder = "Select a source...",
  className,
  sources: propSources,
  loading: propLoading,
  error: propError,
}: SourceSelectorProps) {
  const [open, setOpen] = React.useState(false);
  const [searchValue, setSearchValue] = React.useState("");

  const sources = propSources || EMPTY_SOURCES;
  const loading = propLoading ?? false;
  const error = propError ?? null;

  // Filter sources based on search value
  const filteredSources = React.useMemo(() => {
    if (!searchValue.trim()) return sources;

    const searchLower = searchValue.toLowerCase();
    return sources.filter(
      (source) =>
        source.displayName.toLowerCase().includes(searchLower) ||
        source.name.toLowerCase().includes(searchLower) ||
        source.id.toLowerCase().includes(searchLower),
    );
  }, [sources, searchValue]);

  const selectedSource = React.useMemo(() => {
    return sources.find((source) => source.id === value);
  }, [sources, value]);

  const handleSelect = (sourceId: string) => {
    onValueChange?.(sourceId);
    setOpen(false);
    setSearchValue(""); // Clear search when item is selected
  };

  // Show loading state
  if (loading) {
    return (
      <Button
        variant="outline"
        role="combobox"
        aria-expanded={false}
        className={cn("w-full justify-between", className)}
        disabled
      >
        Loading sources...
        <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
      </Button>
    );
  }

  // Show error state
  if (error) {
    return (
      <Button
        variant="outline"
        role="combobox"
        aria-expanded={false}
        className={cn("text-destructive w-full justify-between", className)}
        disabled
      >
        Error loading sources
        <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
      </Button>
    );
  }

  // Show empty state if no sources available
  if (!loading && sources.length === 0) {
    return (
      <Button
        variant="outline"
        role="combobox"
        aria-expanded={false}
        className={cn(
          "text-muted-foreground w-full justify-between",
          className,
        )}
        disabled
      >
        No sources available
        <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
      </Button>
    );
  }

  return (
    <Popover
      open={open}
      onOpenChange={setOpen}
    >
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          role="combobox"
          aria-expanded={open}
          className={cn("w-full justify-between", className)}
        >
          {selectedSource ? selectedSource.displayName : placeholder}
          <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-full p-0">
        <Command shouldFilter={false}>
          <CommandInput
            placeholder="Search sources..."
            onValueChange={(search) => {
              // Store search value for filtering
              setSearchValue(search);
            }}
          />
          <CommandList>
            <CommandEmpty>No sources found.</CommandEmpty>
            <CommandGroup>
              {filteredSources.map((source, index) => (
                <CommandItem
                  key={`${source.id}-${index}`}
                  value={source.displayName} // Use displayName for search filtering instead of UUID
                  keywords={[source.name, source.id]} // Add additional searchable terms
                  onSelect={() => handleSelect(source.id)}
                >
                  <Check
                    className={cn(
                      "mr-2 h-4 w-4",
                      value === source.id ? "opacity-100" : "opacity-0",
                    )}
                  />
                  <div className="flex flex-col">
                    <span className="font-medium">{source.displayName}</span>
                    {source.name !== source.displayName && (
                      <span className="text-muted-foreground text-xs">
                        {source.id}
                      </span>
                    )}
                  </div>
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
