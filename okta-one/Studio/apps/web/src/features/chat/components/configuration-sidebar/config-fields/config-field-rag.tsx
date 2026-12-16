"use client";

import { useState } from "react";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { useConfigStore } from "@/features/chat/hooks/use-config-store";
import { useAllCollections } from "@/features/collections/useAllCollections";
import { CollectionSourceBadge } from "@/features/collections/CollectionSourceBadge";
import { Check, ChevronsUpDown, Loader2 } from "lucide-react";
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
import { cn } from "@/lib/utils";
import { ConfigurableFieldRAGMetadata } from "@/types/configurable";

interface ConfigFieldRAGProps {
  id: string;
  label: string;
  agentId: string;
  className?: string;
  value?: any;
  setValue?: (value: any) => void;
}

export function ConfigFieldRAG({
  id,
  label,
  agentId,
  className,
  value: externalValue,
  setValue: externalSetValue,
}: ConfigFieldRAGProps) {
  const { collections, loading, error } = useAllCollections();
  const store = useConfigStore();
  const actualAgentId = `${agentId}:rag`;
  const [open, setOpen] = useState(false);

  const isExternallyManaged = externalSetValue !== undefined;

  const defaults = (
    isExternallyManaged
      ? externalValue
      : store.configsByAgentId[actualAgentId]?.[label]
  ) as ConfigurableFieldRAGMetadata["default"];

  if (!defaults) {
    return null;
  }

  const selectedCollections = defaults.collections?.length
    ? defaults.collections
    : [];

  const handleSelect = (collectionId: string) => {
    // For single selection: replace the entire array with just the selected collection
    const newValue = selectedCollections.includes(collectionId)
      ? [] // Deselect if already selected
      : [collectionId]; // Select only this collection (replace any previous selection)

    if (isExternallyManaged) {
      externalSetValue({
        ...defaults,
        collections: newValue,
      });
      return;
    }

    store.updateConfig(actualAgentId, label, {
      ...defaults,
      collections: newValue, // Single collection array
    });
  };

  const getCollectionNameFromId = (collectionId: string) => {
    // Use collection.id since that's what the API returns
    const collection = collections.find((c) => c.id === collectionId);
    return collection?.name ?? "Unknown Collection";
  };

  const getSelectedCollectionDetails = () => {
    if (selectedCollections.length === 0) return null;
    const collection = collections.find((c) => c.id === selectedCollections[0]);
    return collection?.details ?? null;
  };

  const selectedCollectionDetails = getSelectedCollectionDetails();

  return (
    <div className={cn("flex w-full flex-col items-start gap-2", className)}>
      <Label
        htmlFor={id}
        className="text-sm font-medium"
      >
        Select Collection ({collections.length} available)
      </Label>
      {error && (
        <p className="text-xs text-red-600">
          Failed to load collections. Try refreshing.
        </p>
      )}
      <Popover
        open={open}
        onOpenChange={setOpen}
      >
        <PopoverTrigger asChild>
          <Button
            variant="outline"
            role="combobox"
            aria-expanded={open}
            className="w-full justify-between"
          >
            {selectedCollections.length > 0
              ? getCollectionNameFromId(selectedCollections[0])
              : "Select a collection"}
            <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
          </Button>
        </PopoverTrigger>
        <PopoverContent
          className="w-full p-0"
          align="start"
        >
          <Command className="w-full">
            <CommandInput placeholder="Search collections..." />
            <CommandList>
              {loading && (
                <div className="text-muted-foreground flex items-center gap-2 px-3 py-2 text-sm">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Loading collections...
                </div>
              )}
              <CommandEmpty>No collections found.</CommandEmpty>
              <CommandGroup>
                {collections.map((collection) => (
                  <CommandItem
                    key={collection.id}
                    value={collection.id}
                    onSelect={() => handleSelect(collection.id)}
                    className="flex items-center justify-between"
                  >
                    <Check
                      className={cn(
                        "ml-auto h-4 w-4",
                        selectedCollections.includes(collection.id)
                          ? "opacity-100"
                          : "opacity-0",
                      )}
                    />
                    <p className="line-clamp-1 flex-1 truncate pr-2">
                      {collection.name}
                    </p>
                    <CollectionSourceBadge
                      source={collection.source}
                      className="ml-2"
                    />
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>

      {/* Collection Details */}
      {selectedCollectionDetails && selectedCollectionDetails.length > 0 && (
        <div className="bg-muted/30 mt-4 w-full rounded-lg border p-3">
          <h4 className="mb-2 text-sm font-medium">Collection Details</h4>
          <div className="space-y-3">
            {selectedCollectionDetails.map((detail, index) => (
              <div
                key={detail.id || index}
                className="border-primary/20 border-l-2 pl-3"
              >
                <div className="text-foreground mb-1 text-sm font-medium">
                  {detail.datasource_type}
                </div>
                <div className="space-y-1">
                  <div className="text-muted-foreground text-xs">
                    <span className="font-medium">Name:</span>{" "}
                    {detail.datasource_name}
                  </div>
                  <div className="text-muted-foreground text-xs">
                    <span className="font-medium">URL:</span>{" "}
                    {detail.datasource_url}
                  </div>
                  <div className="inline-flex items-center">
                    <span
                      className={`inline-flex items-center rounded-md px-2 py-1 text-xs font-medium ${
                        detail.status === "ready"
                          ? "bg-green-100 text-green-700"
                          : detail.status === "in progress"
                            ? "bg-yellow-100 text-yellow-700"
                            : "bg-gray-100 text-gray-700"
                      }`}
                    >
                      {detail.status}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
