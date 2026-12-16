import type { OwnershipUser } from "./owners";

// Copy the Define ownership step and its add dialog read. Each flow supplies its
// own strings, so the shared step carries no expert-agent or RAG text.
export type OwnershipCopy = {
  title: () => string;
  description: () => string;
  ownersTitle: (count: number) => string;
  ownersDescription: () => string;
  add: () => string;
  addTitle: () => string;
  addDescription: () => string;
  addOwners: () => string;
  added: (owner: OwnershipUser) => string;
  addedMultiple: (count: number) => string;
  removed: (owner: OwnershipUser) => string;
  removedMultiple: (count: number) => string;
  cancel: () => string;
  columns: { name: () => string; email: () => string };
  dismissSuccess: () => string;
  lookupError: () => string;
  lookupLabel: () => string;
  noUsers: () => string;
  primary: () => string;
  remove: () => string;
  removeOwner: (name: string) => string;
  retry: () => string;
  search: () => string;
  searchPrompt: () => string;
  searching: () => string;
};
