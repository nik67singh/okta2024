"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { ListingPageTemplate } from "@/components/common/listing";
import { EvalChatHistoryTab } from "@/features/observability/eval-chat-history-tab";
import { FeedbackTab } from "@/features/observability/feedback-tab";
import { ConnectOktaResources } from "@/features/connections/components/connect-okta-resources";
import type { ObservabilityFilters } from "@/features/observability/observability-filter-model";
import { observabilityT } from "@/features/observability/translations";
import { apiClient } from "@/lib/apiClient";

function toLocalIsoDate(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function initialFilters(): ObservabilityFilters {
  const end = new Date();
  const start = new Date(end);
  start.setDate(start.getDate() - 7);
  return {
    endDate: toLocalIsoDate(end),
    selectedAgentIds: [],
    startDate: toLocalIsoDate(start),
    timeZone: "UTC",
  };
}

export default function ObservabilityPage() {
  const agentsQuery = apiClient.skills.useList();
  const agents = useMemo(() => agentsQuery.data ?? [], [agentsQuery.data]);
  const initializedAgents = useRef(false);
  const [filters, setFilters] = useState<ObservabilityFilters>(initialFilters);

  useEffect(() => {
    if (initializedAgents.current || agentsQuery.isLoading) return;
    initializedAgents.current = true;
    setFilters((current) => ({
      ...current,
      selectedAgentIds: agents.map((agent) => agent.skill_id),
    }));
  }, [agents, agentsQuery.isLoading]);

  return (
    <ListingPageTemplate<never>
      title={observabilityT.title()}
      description={observabilityT.description()}
      headerAction={
        <ConnectOktaResources
          connectActionLabel={observabilityT.connectToDex()}
        />
      }
      tabQueryParam="tab"
      tabs={[
        {
          id: "user-feedback",
          label: observabilityT.tabs.userFeedback(),
          content: (
            <FeedbackTab
              agents={agents}
              filters={filters}
              isAgentsError={Boolean(agentsQuery.isError)}
              isAgentsLoading={Boolean(agentsQuery.isLoading)}
            />
          ),
        },
        {
          id: "eval-chat-history",
          isDisabled: true,
          label: observabilityT.tabs.evalChatHistory(),
          content: <EvalChatHistoryTab />,
        },
      ]}
    />
  );
}
