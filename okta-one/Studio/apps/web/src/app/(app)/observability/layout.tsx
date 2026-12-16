import type { ReactNode } from "react";

import { RequireStudioRole } from "@/components/common/access/RequireStudioRole";

export default function Layout({ children }: { children: ReactNode }) {
  return <RequireStudioRole page="observability">{children}</RequireStudioRole>;
}
