import { DynamoDBClient, ScanCommand } from "@aws-sdk/client-dynamodb";
import { Collection } from "@/types/collection";

// Use profile-based credentials for DynamoDB access
const dynamoClient = new DynamoDBClient({
  region: (globalThis as any).process?.env?.AWS_REGION || "us-west-2",
  // Let AWS SDK use default credential chain (profile, env vars, etc.)
});

const TABLE_NAME = "OAP-collections";

/**
 * Interface for OAP-collections table structure
 */
export interface OAPCollection {
  Collection_name: string; // Partition key
  Status: string; // Sort key
  collection: Record<string, any>; // Map of collection metadata
  kendra_attribute_filter: Record<string, any>; // Map for Kendra filters
  kendra_index_id: string; // Kendra index ID
}

/**
 * Interface for collection details to display in UI
 */
export interface CollectionDetail {
  key: string;
  values: string[];
  displayValues: string[]; // Formatted for UI display (key_1, key_2, etc.)
}

/**
 * Fetch collections from OAP-collections DynamoDB table
 */
export async function getOAPCollections(): Promise<Collection[]> {
  try {
    const command = new ScanCommand({
      TableName: TABLE_NAME,
      // Project only the fields we need
      ProjectionExpression:
        "Collection_name, #status, #collection, kendra_attribute_filter, kendra_index_id",
      ExpressionAttributeNames: {
        "#status": "Status", // Status is a reserved word in DynamoDB
        "#collection": "collection", // collection is a reserved word in DynamoDB
      },
    });

    const response = await dynamoClient.send(command);

    if (!response.Items || response.Items.length === 0) {
      console.log("No items found in OAP-collections table");
      return [];
    }

    // Convert DynamoDB items to Collection format
    const collections: Collection[] = response.Items.map((item: any) => {
      const collectionName = item.Collection_name?.S || "";
      const status = item.Status?.S || "";
      const collectionMap = item.collection?.M || {};
      const kendraFilter = item.kendra_attribute_filter?.M || {};
      const kendraIndexId = item.kendra_index_id?.S || "";

      return {
        name: collectionName,
        uuid: `oap-${collectionName.toLowerCase().replace(/[^a-z0-9]/g, "-")}`,
        metadata: {
          description: `OAP Collection: ${collectionName}`,
          source: "oap-collections",
          table: TABLE_NAME,
          status: status,
          kendra_index_id: kendraIndexId,
          collection_details: parseCollectionMap(collectionMap),
          kendra_filter: parseKendraFilter(kendraFilter),
        },
      };
    });

    console.log(
      `Successfully loaded ${collections.length} collections from OAP-collections table`,
    );
    return collections;
  } catch (error: any) {
    console.error("Error fetching OAP collections:", error.message);

    // Return empty array when DynamoDB is not accessible
    return [];
  }
}

/**
 * Parse collection map from DynamoDB format to structured data
 */
function parseCollectionMap(collectionMap: any): CollectionDetail[] {
  const details: CollectionDetail[] = [];

  Object.keys(collectionMap).forEach((key) => {
    const value = collectionMap[key];
    let values: string[] = [];

    // Handle different DynamoDB types
    if (value.S) {
      values = [value.S];
    } else if (value.SS) {
      values = value.SS;
    } else if (value.L) {
      values = value.L.map((item: any) => item.S || JSON.stringify(item));
    } else if (value.M) {
      values = [JSON.stringify(value.M)];
    } else {
      values = [JSON.stringify(value)];
    }

    // Skip empty lists/values
    if (values.length === 0 || (values.length === 1 && !values[0])) {
      return;
    }

    // Create display values (key_1, key_2, etc. for multiple values)
    const displayValues =
      values.length > 1
        ? values.map((val, index) => `${key}_${index + 1}: ${val}`)
        : [`${key}: ${values[0]}`];

    details.push({
      key,
      values,
      displayValues,
    });
  });

  return details;
}

/**
 * Parse Kendra attribute filter from DynamoDB format
 */
function parseKendraFilter(kendraFilter: any): Record<string, any> {
  const filter: Record<string, any> = {};

  Object.keys(kendraFilter).forEach((key) => {
    const value = kendraFilter[key];
    if (value.S) {
      filter[key] = value.S;
    } else if (value.SS) {
      filter[key] = value.SS;
    } else if (value.M) {
      filter[key] = parseKendraFilter(value.M); // Recursive for nested maps
    } else {
      filter[key] = value;
    }
  });

  return filter;
}

/**
 * Get collection details for a specific collection name
 */
export async function getCollectionDetails(
  collectionName: string,
): Promise<CollectionDetail[] | null> {
  try {
    const collections = await getOAPCollections();
    const collection = collections.find((c) => c.name === collectionName);

    if (!collection) {
      console.warn("Collection not found: ", collectionName);
      return null;
    }

    return collection.metadata.collection_details || [];
  } catch (error: any) {
    console.error(
      "Error getting collection details for",
      collectionName,
      error.message,
    );
    return null;
  }
}

// Export for backward compatibility
export const getDynamoDBCollections = getOAPCollections;
