import type { OwnershipUser } from "@/components/common/ownership/owners";

export type CollectionDraft = {
  description: string;
  // Present only when editing an existing collection; absent for a new one.
  id?: string;
  name: string;
  owners: OwnershipUser[];
  selectedDataSourceIds: string[];
};

export type SetupField = "description" | "name";
export type SetupErrors = Partial<Record<SetupField, string>>;

export type RowSelectionState = Record<string, boolean>;
