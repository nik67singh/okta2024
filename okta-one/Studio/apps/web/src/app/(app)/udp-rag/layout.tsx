import type { ReactNode } from "react";

import { RequireStudioRole } from "@/components/common/access/RequireStudioRole";

// Server-side layout for the entire /udp-rag tree.
// The UDP RAG feature itself is now accessible to all authenticated users.
// Access control for specific UDP RAG operations is enforced at the API level;
// RequireStudioRole only swaps in the access-required state for a no-role user.
export default async function UdpRagLayout({
  children,
}: {
  children: ReactNode;
}) {
  return <RequireStudioRole page="data">{children}</RequireStudioRole>;
}
