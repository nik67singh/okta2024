export type Collection = {
  name: string;
  id: string; // Changed from uuid to id to match API response
  description?: string; // Add description field for main database
  status?: string; // Add status field for main database
  metadata?: {
    description?: string;
    [key: string]: any;
  };
};

export interface CollectionUpdate {
  name?: string;
  description?: string;
  status?: string;
}
