import { useState, useEffect } from "react";
import { API_ENDPOINTS } from "@/lib/api-config";

export interface DataTypeMapping {
  datasource_type: string;
  datasource_field_name: string;
  description?: string;
}

export function useDataTypeMappings() {
  const [mappings, setMappings] = useState<DataTypeMapping[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchMappings = async () => {
    try {
      setLoading(true);
      console.log("Fetching from URL:", API_ENDPOINTS.datatypemappings);

      const response = await fetch(API_ENDPOINTS.datatypemappings);

      if (!response.ok) {
        throw new Error(
          `Failed to fetch data type mappings: ${response.statusText}`,
        );
      }

      const data = await response.json();
      console.log("Fetched mappings from database:", data);
      setMappings(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "An error occurred");
      setMappings([]); // Clear mappings on error - no fallback data
      console.error("Error fetching data type mappings:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchMappings();
  }, []);

  const getFieldNameForType = (datasourceType: string): string => {
    const mapping = mappings.find((m) => m.datasource_type === datasourceType);
    return mapping?.datasource_field_name || "url";
  };

  const getAvailableTypes = (): DataTypeMapping[] => {
    return mappings;
  };

  const getFieldLabel = (datasourceType: string): string => {
    const mapping = mappings.find((m) => m.datasource_type === datasourceType);
    if (mapping?.datasource_field_name) {
      // Use the actual field name from the database
      return mapping.datasource_field_name;
    }
    return "URL/Path";
  };

  const getFieldPlaceholder = (datasourceType: string): string => {
    const mapping = mappings.find((m) => m.datasource_type === datasourceType);
    if (!mapping?.datasource_field_name) return "Enter source location";

    const fieldName = mapping.datasource_field_name.toLowerCase();

    // Map based on the actual field names from your database
    if (fieldName.includes("api endpoint"))
      return "https://api.example.com/endpoint";
    if (fieldName.includes("space_url") || fieldName.includes("confluence url"))
      return "https://company.atlassian.net/wiki";
    if (
      fieldName.includes("connection_string") ||
      fieldName.includes("connection url")
    )
      return "postgresql://user:pass@host:port/db";
    if (fieldName.includes("google drive") || fieldName.includes("folder url"))
      return "https://drive.google.com/drive/folders/id";
    if (fieldName.includes("github") || fieldName.includes("repository url"))
      return "https://github.com/owner/repo";
    if (fieldName.includes("jdbc"))
      return "jdbc:postgresql://host:port/database";
    if (fieldName.includes("notion") || fieldName.includes("page url"))
      return "https://notion.so/page-id";
    if (fieldName.includes("bucket path") || fieldName.includes("s3"))
      return "s3://bucket-name/path";
    if (fieldName.includes("sharepoint")) return "https://site.sharepoint.com";
    if (fieldName.includes("slack") || fieldName.includes("channel"))
      return "/general or #channel-name";
    if (fieldName.includes("web page url") || fieldName.includes("url"))
      return "https://example.com";

    return "Enter " + mapping.datasource_field_name.toLowerCase();
  };

  return {
    mappings,
    loading,
    error,
    getFieldNameForType,
    getAvailableTypes,
    getFieldLabel,
    getFieldPlaceholder,
    refetch: fetchMappings,
  };
}
