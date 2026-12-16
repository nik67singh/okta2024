"use client";

import type React from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { AlertCircle } from "lucide-react";
import { Textarea } from "@/components/ui/textarea";
import { DESCRIPTION_MAX_LENGTH } from "@/constants";
import { useState, useEffect } from "react";
import { Collection, CollectionUpdate } from "@/types/collection";

interface EditCollectionDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  collection: Collection | null;
  onUpdate: (id: string, data: CollectionUpdate) => Promise<void>;
}

export function EditCollectionDialog({
  open,
  onOpenChange,
  collection,
  onUpdate,
}: EditCollectionDialogProps) {
  const [loading, setLoading] = useState(false);
  const [collectionName, setCollectionName] = useState("");
  const [collectionDescription, setCollectionDescription] = useState("");

  // Reset form when collection changes or dialog opens
  useEffect(() => {
    if (collection && open) {
      setCollectionName(collection.name || "");
      setCollectionDescription(collection.description || "");
    }
  }, [collection, open]);

  const isDescriptionTooLong =
    collectionDescription.length > DESCRIPTION_MAX_LENGTH;

  const handleSubmit = async () => {
    if (!collectionName.trim() || !collection) return;

    setLoading(true);
    try {
      await onUpdate(collection.id, {
        name: collectionName.trim(),
        description: collectionDescription.trim() || undefined,
      });
      onOpenChange(false);
    } catch (error) {
      console.error("Failed to update collection:", error);
    } finally {
      setLoading(false);
    }
  };

  const handleCancel = () => {
    // Reset form to original values
    if (collection) {
      setCollectionName(collection.name || "");
      setCollectionDescription(collection.description || "");
    }
    onOpenChange(false);
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Edit Collection</DialogTitle>
          <DialogDescription>
            Update the name and description for this collection.
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-4 py-4">
          <div className="grid grid-cols-4 items-center gap-4">
            <Label
              htmlFor="collection-name"
              className="text-right"
            >
              Name
            </Label>
            <Input
              id="collection-name"
              value={collectionName}
              onChange={(e) => setCollectionName(e.target.value)}
              className="col-span-3"
            />
          </div>
          <div className="grid grid-cols-4 items-start gap-4">
            <Label
              htmlFor="collection-description"
              className="text-right"
            >
              Description
            </Label>
            <div className="col-span-3 space-y-2">
              <Textarea
                id="collection-description"
                value={collectionDescription}
                onChange={(e) => setCollectionDescription(e.target.value)}
              />
              <div className="text-muted-foreground text-right text-xs">
                {collectionDescription.length}/{DESCRIPTION_MAX_LENGTH}{" "}
                characters
              </div>
            </div>
          </div>
          {isDescriptionTooLong && (
            <div className="mt-2">
              <Alert variant="destructive">
                <AlertCircle className="h-4 w-4" />
                <AlertDescription>
                  Description exceeds the maximum length of{" "}
                  {DESCRIPTION_MAX_LENGTH} characters.
                </AlertDescription>
              </Alert>
            </div>
          )}
        </div>
        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={handleCancel}
          >
            Cancel
          </Button>
          <Button
            onClick={handleSubmit}
            disabled={!collectionName.trim() || isDescriptionTooLong || loading}
          >
            {loading ? "Updating..." : "Update Collection"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
