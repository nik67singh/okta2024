import { Suspense, type ReactNode } from "react";
import { Toaster } from "@/components/ui/sonner";
import { RequireStudioRole } from "@/components/common/access/RequireStudioRole";

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <>
      <Toaster />
      <RequireStudioRole page="datasets">
        <Suspense>{children}</Suspense>
      </RequireStudioRole>
    </>
  );
}
