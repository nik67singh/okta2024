import { notFound } from "next/navigation";
import EditExpertAgentPage from "@/app/(app)/coworker-skills/[skill_id]/edit/page";
import { AuthProvider } from "@/providers/Auth";
import { CapabilityProvider } from "@/providers/Capability";
import { NavigationGuardProvider } from "next-navigation-guard";

export default function EditExpertAgentHarnessPage() {
  if (process.env.NODE_ENV === "production") notFound();

  return (
    <AuthProvider>
      <CapabilityProvider>
        <NavigationGuardProvider>
          <EditExpertAgentPage />
        </NavigationGuardProvider>
      </CapabilityProvider>
    </AuthProvider>
  );
}
