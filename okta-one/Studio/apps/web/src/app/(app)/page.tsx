"use client";

import { Dashboard } from "@/features/dashboard/components/Dashboard";
import { RequireStudioRole } from "@/components/common/access";

export default function DashboardPage() {
  return (
    <RequireStudioRole page="dashboard">
      <Dashboard />
    </RequireStudioRole>
  );
}
