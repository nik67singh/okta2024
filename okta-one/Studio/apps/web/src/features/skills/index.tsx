import { Suspense } from "react";
import { SkillsDashboard } from "./components/skills-dashboard";
import { LoadingSpinner } from "@/components/ui/loading-spinner";

export default function SkillsInterface() {
  return (
    <Suspense fallback={<LoadingSpinner label="Loading Coworker Skills..." />}>
      <SkillsDashboard />
    </Suspense>
  );
}
