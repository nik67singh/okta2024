/**
 * Utility functions for working with Auth0 permissions and JWT tokens
 */

interface JWTPayload {
  permissions?: string[];
  scope?: string;
  [key: string]: any;
}

/**
 * Decode a JWT token (without verification - only for reading client-side)
 * This is safe for reading permissions since the token comes from Auth0
 */
export function decodeJWT(token: string): JWTPayload | null {
  try {
    // Check if this is actually a JWT token (should have 3 parts separated by dots)
    if (!token || typeof token !== "string") {
      return null;
    }

    const parts = token.split(".");

    // Handle different token formats
    if (parts.length === 5) {
      // Try to extract standard JWT from the 5-part token
      // Sometimes Auth0 returns tokens like: prefix.header.payload.signature.suffix
      // Let's try different combinations

      const combinations = [
        [0, 1, 2], // parts 0, 1, 2
        [1, 2, 3], // parts 1, 2, 3
        [2, 3, 4], // parts 2, 3, 4
        [0, 2, 4], // parts 0, 2, 4 (skip middle parts)
      ];

      for (const [h, p, s] of combinations) {
        try {
          const testToken = `${parts[h]}.${parts[p]}.${parts[s]}`;
          const result = tryDecodeStandardJWT(testToken);
          if (result) {
            return result;
          }
        } catch (_e) {
          // Try next combination
        }
      }

      return null;
    }

    if (parts.length !== 3) {
      return null;
    }

    // Standard 3-part JWT
    return tryDecodeStandardJWT(token);
  } catch (_error) {
    return null;
  }
}

/**
 * Try to decode a standard 3-part JWT token
 */
function tryDecodeStandardJWT(token: string): JWTPayload | null {
  const [_header, payload, _signature] = token.split(".");

  if (!payload) {
    return null;
  }

  // Decode the base64url payload
  let base64 = payload.replace(/-/g, "+").replace(/_/g, "/");

  // Add padding if necessary
  while (base64.length % 4) {
    base64 += "=";
  }

  let jsonPayload;
  try {
    // Try simple atob first
    const decoded = atob(base64);
    jsonPayload = decoded;
  } catch (_simpleError) {
    // Fallback to URL decode method
    const decoded = atob(base64);
    jsonPayload = decodeURIComponent(
      decoded
        .split("")
        .map(function (c) {
          return "%" + ("00" + c.charCodeAt(0).toString(16)).slice(-2);
        })
        .join(""),
    );
  }

  const parsed = JSON.parse(jsonPayload);
  return parsed;
}

/**
 * Get permissions from an Auth0 access token
 */
export function getPermissionsFromToken(accessToken: string): string[] {
  const payload = decodeJWT(accessToken);

  if (!payload) {
    return [];
  }

  // Check for permissions in various possible locations in Auth0 tokens
  let permissions: string[] = [];

  // Method 1: Direct permissions array (RBAC with permissions in token)
  if (Array.isArray(payload.permissions)) {
    permissions = payload.permissions;
  }

  // Method 2: Check in scope string (space-separated)
  else if (
    typeof payload.scope === "string" &&
    payload.scope.includes("assistant:")
  ) {
    permissions = payload.scope
      .split(" ")
      .filter((s) => s.includes("assistant:"));
  }

  // Method 3: Check custom claims (Auth0 sometimes puts permissions here)
  else if (payload["https://open-agent-platform.com/permissions"]) {
    permissions = payload["https://open-agent-platform.com/permissions"];
  }

  // Method 4: Check other common Auth0 permission locations
  else if (payload.authorization?.permissions) {
    permissions = payload.authorization.permissions;
  }

  // Method 5: Check user_metadata or app_metadata
  else if (
    payload.user_metadata?.permissions ||
    payload.app_metadata?.permissions
  ) {
    permissions =
      payload.user_metadata?.permissions ||
      payload.app_metadata?.permissions ||
      [];
  }

  return permissions;
}

/**
 * Check if user has permission to access a specific assistant
 */
export function hasAssistantPermission(
  permissions: string[],
  assistantId: string,
): boolean {
  // Check for specific assistant permission (UUID-based)
  const specificPermission = `assistant:${assistantId}:access`;

  // Check for wildcard permission (access to all assistants)
  const wildcardPermission = "assistant:*:access";

  return (
    permissions.includes(specificPermission) ||
    permissions.includes(wildcardPermission)
  );
}

/**
 * Check if user has permission to access a specific assistant by graph_id
 */
export function hasGraphPermission(
  permissions: string[],
  graphId: string,
): boolean {
  // Check for specific graph permission
  const specificPermission = `assistant:${graphId}:access`;

  // Check for wildcard permission (access to all assistants)
  const wildcardPermission = "assistant:*:access";

  return (
    permissions.includes(specificPermission) ||
    permissions.includes(wildcardPermission)
  );
}

/**
 * Filter assistants based on user permissions using graph_id
 */
export function filterAssistantsByPermissions<
  T extends { assistant_id: string; graph_id?: string },
>(assistants: T[], permissions: string[]): T[] {
  // SECURITY: If no permissions, deny access to all assistants
  if (!permissions.length) {
    return []; // Return empty array - no access
  }

  const filtered = assistants.filter((assistant) => {
    // First check by graph_id if available (preferred method)
    if (assistant.graph_id) {
      const hasGraphAccess = hasGraphPermission(
        permissions,
        assistant.graph_id,
      );
      return hasGraphAccess;
    } else {
      // Fallback to assistant_id if no graph_id
      const hasAssistantAccess = hasAssistantPermission(
        permissions,
        assistant.assistant_id,
      );
      return hasAssistantAccess;
    }
  });

  return filtered;
}

/**
 * Get all assistant IDs that the user has permission to access
 */
export function getAccessibleAssistantIds(permissions: string[]): string[] {
  const assistantPermissions = permissions.filter(
    (p) => p.startsWith("assistant:") && p.endsWith(":access"),
  );

  // If wildcard permission exists, return special indicator
  if (assistantPermissions.some((p) => p === "assistant:*:access")) {
    return ["*"]; // Special case indicating access to all
  }

  // Extract assistant IDs from permissions
  return assistantPermissions
    .map((p) => p.replace("assistant:", "").replace(":access", ""))
    .filter((id) => id !== "*");
}
