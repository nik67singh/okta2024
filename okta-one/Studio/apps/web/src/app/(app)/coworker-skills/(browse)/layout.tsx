"use client";

import React from "react";

import ErrorBoundary from "@/components/ErrorBoundary";
import { TableSkeleton } from "@/components/common/feedback";
import { ListingPageTemplate } from "@/components/common/listing";
import { SkillsDashboard as SkillsDashboardNew } from "@/features/skills/components/skills-dashboard-new";
import { expertAgentsTranslations } from "@/features/skills/components/skills-dashboard-new/translations";
import { appRouteTranslations } from "../../translations";

function CoworkerSkillsLoadingState() {
  return (
    <ListingPageTemplate
      content={
        <TableSkeleton
          columns={7}
          label={appRouteTranslations.loading.expertAgents()}
          rows={10}
        />
      }
      description={expertAgentsTranslations.page.description()}
      primaryAction={{
        isDisabled: true,
        label: expertAgentsTranslations.page.create(),
      }}
      title={expertAgentsTranslations.page.title(0)}
    />
  );
}

export default function CoworkerSkillsBrowseLayout({
  children,
}: {
  children: React.ReactNode;
}): React.ReactNode {
  return (
    <React.Suspense fallback={<CoworkerSkillsLoadingState />}>
      <ErrorBoundary>
        <SkillsDashboardNew />
        {children}
      </ErrorBoundary>
    </React.Suspense>
  );
}
