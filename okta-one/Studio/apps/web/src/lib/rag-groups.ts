// Single source of truth for the Okta group names behind the UDP RAG features.
// Group membership arrives solely from the Okta JWT `groups` claim, surfaced as
// `permissions` by providers/Auth. Overridable per-env via NEXT_PUBLIC_UDP_RAG_*_GROUP
// — kept in sync with the API defaults (UDP_RAG_ADMIN_GROUP in config.py).
// UDP Data is accessible to all authenticated users; only Test RAG is admin-gated.
export const UDP_RAG_ADMIN_GROUP =
  process.env.NEXT_PUBLIC_UDP_RAG_ADMIN_GROUP || "udp-rag-test-admins";

// The rule for the "TEST UDP RAG" tab: UDP_RAG_ADMIN_GROUP membership only.
// Mirrors rag_proxy.require_rag_admin and the /api/rag/access isAdmin probe.
export function isTestRagAdmin(permissions: string[]): boolean {
  return permissions.includes(UDP_RAG_ADMIN_GROUP);
}

// The rule for UDP Data's approve/reject actions: super_admin role AND
// UDP_RAG_ADMIN_GROUP membership. Mirrors the backend's dual gate
// (middleware/rbac.is_rag_admin_principal, rag/routes.py::_require_udp_rag_admin).
export function canApproveUdpRagResources(
  permissions: string[],
  isSuperAdmin: boolean,
): boolean {
  return isSuperAdmin && permissions.includes(UDP_RAG_ADMIN_GROUP);
}
