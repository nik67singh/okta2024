"use client";

import Link from "next/link";
import dynamic from "next/dynamic";
import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  HueBlue500,
  HueGreen500,
  HueNeutral400,
  HueNeutral600,
  HueRed500,
  HueYellow500,
} from "@okta/odyssey-design-tokens";
import { Box, Button, Heading4, Paragraph } from "@okta/odyssey-react-mui";

import { SkeletonShimmer } from "@/components/common/feedback";
import { apiClient } from "@/lib/apiClient";
import { getSkillStatusLabel } from "@/features/skills/skill-status";
import { getToolStatusLabel } from "@/features/tools/tool-status";
import { SKILL_STATUS_VALUES, TOOL_STATUS_VALUES } from "@/types/studio-status";
import { dashboardTranslations as t } from "../translations";
import { DashboardWidget } from "./DashboardWidget";
import { myStatusStyles as styles } from "./MyStatus.styles";

const DonutChart = dynamic(
  () => import("./DonutChart").then((module) => module.DonutChart),
  {
    loading: () => (
      <SkeletonShimmer
        height={82}
        width={82}
      />
    ),
    ssr: false,
  },
);

type SectionName = "coworkerSkills" | "dataSources" | "experiments" | "tools";
type Summary = {
  total: number;
  statuses: Record<string, number>;
  error: string | null;
};
type Overview = Partial<Record<SectionName, Summary | null>>;

const sections: Array<{ key: SectionName; title: string }> = [
  { key: "coworkerSkills", title: "Coworker skill" },
  { key: "dataSources", title: "Data sources" },
  { key: "experiments", title: "Latest experiments" },
  { key: "tools", title: "Tools" },
];
const sectionLinkLabels: Record<SectionName, string> = {
  coworkerSkills: "coworker skills",
  dataSources: "data sources",
  experiments: "latest experiments",
  tools: "tools",
};
const colors: Record<string, string> = {
  Active: HueGreen500,
  Pending: HueYellow500,
  Draft: HueNeutral400,
  Staging: HueBlue500,
  Failed: HueRed500,
  Passed: HueGreen500,
  Deactivated: HueNeutral600,
  Disabled: HueRed500,
};

// The API labels each skill and tool bucket with its capitalized status value
// (apps/api/dashboard.py), so every bucket links to exactly that status.
function bucketsByLabel(values: readonly string[]) {
  return Object.fromEntries(
    values.map((value) => [
      value.charAt(0).toUpperCase() + value.slice(1),
      value,
    ]),
  );
}

const sectionRoutes: Record<
  SectionName,
  { path: string; ownerFilter?: [string, string]; statusFilter?: string }
> = {
  coworkerSkills: {
    path: "/coworker-skills",
    ownerFilter: ["owner", "mine"],
    statusFilter: "dashboardStatus",
  },
  dataSources: {
    path: "/udp-rag",
    ownerFilter: ["dataSourceOwnership", "mine"],
    statusFilter: "dataSourceStatus",
  },
  // A dataset has no status to filter by (BTGAI-3771), so every bucket opens the user's datasets.
  experiments: {
    path: "/datasets",
    ownerFilter: ["runBy", "mine"],
  },
  tools: { path: "/tools", statusFilter: "status" },
};

const sectionStatusValues: Record<SectionName, Record<string, string>> = {
  coworkerSkills: bucketsByLabel(SKILL_STATUS_VALUES),
  dataSources: {
    Active: "active",
    Draft: "draft",
    Failed: "failed",
    Pending: "pending",
  },
  experiments: { Failed: "failed", Passed: "passed" },
  tools: bucketsByLabel(TOOL_STATUS_VALUES),
};

const sectionStatusLabels: Partial<
  Record<SectionName, (status: string) => string>
> = {
  coworkerSkills: getSkillStatusLabel,
  tools: getToolStatusLabel,
};

function statusLabel(section: SectionName, name: string) {
  const status = sectionStatusValues[section][name];
  const label = sectionStatusLabels[section];
  return status && label ? label(status) : name;
}

function sectionHref(section: SectionName, status?: string) {
  const route = sectionRoutes[section];
  const params = new URLSearchParams();
  if (section === "dataSources") params.set("tab", "data-sources");
  if (route.ownerFilter) params.set(...route.ownerFilter);
  if (status && route.statusFilter) params.set(route.statusFilter, status);
  const query = params.toString();
  return query ? `${route.path}?${query}` : route.path;
}

async function fetchOverview(section?: SectionName): Promise<Overview> {
  return apiClient.dashboard.overview(
    section ? { section } : undefined,
  ) as Promise<Overview>;
}

function StatusPanel({
  section,
  initial,
}: {
  section: (typeof sections)[number];
  initial?: Summary | null;
}) {
  const query = useQuery({
    queryKey: ["dashboard", "overview", section.key],
    queryFn: async () =>
      (await fetchOverview(section.key))[section.key] ?? null,
    enabled: false,
    initialData: initial,
  });
  const data = query.data;
  return (
    <Box sx={styles.panel}>
      <Box sx={styles.panelHeading}>
        <Heading4>{section.title}</Heading4>
      </Box>
      {data?.error || query.isError ? (
        <Box
          sx={styles.state}
          role="alert"
        >
          <Paragraph>{t.myStatus.error()}</Paragraph>
          <Button
            label={t.myStatus.retry()}
            onClick={() => void query.refetch()}
            variant="secondary"
          />
        </Box>
      ) : (
        <Box sx={styles.content}>
          <Box sx={styles.chart}>
            <Link
              aria-label={`View all ${sectionLinkLabels[section.key]}`}
              href={sectionHref(section.key)}
              style={styles.chartLink}
            >
              <DonutChart
                colors={colors}
                statuses={data?.statuses ?? {}}
              />
            </Link>
          </Box>
          <Box sx={styles.statusList}>
            {Object.entries(data?.statuses ?? {}).map(([name, value]) => {
              const row = (
                <>
                  <Box
                    aria-hidden
                    sx={{
                      backgroundColor: colors[name],
                      borderRadius: "50%",
                      blockSize: "0.6rem",
                      inlineSize: "0.6rem",
                    }}
                  />
                  <Paragraph color="textSecondary">
                    {statusLabel(section.key, name)}
                  </Paragraph>
                  <Box
                    component="span"
                    sx={styles.statusValue}
                  >
                    {value}
                  </Box>
                </>
              );
              const status = sectionStatusValues[section.key][name];

              return status ? (
                <Link
                  aria-label={`View ${statusLabel(section.key, name).toLowerCase()} ${sectionLinkLabels[section.key]}: ${value}`}
                  href={sectionHref(section.key, status)}
                  key={name}
                  style={styles.statusLink}
                >
                  {row}
                </Link>
              ) : (
                <Box
                  key={name}
                  sx={styles.statusRow}
                >
                  {row}
                </Box>
              );
            })}
          </Box>
        </Box>
      )}
    </Box>
  );
}

function StatusPanelShimmer({ label }: { label: string }) {
  return (
    <div
      aria-label={label}
      role="group"
    >
      <Box sx={styles.panel}>
        <SkeletonShimmer
          height={20}
          width="50%"
        />
        <Box sx={styles.content}>
          <Box sx={styles.shimmerDonut}>
            <SkeletonShimmer
              height={80}
              width={80}
            />
          </Box>
          <Box sx={styles.shimmerLegend}>
            <SkeletonShimmer height={16} />
            <SkeletonShimmer
              height={16}
              width="84%"
            />
            <SkeletonShimmer
              height={16}
              width="75%"
            />
          </Box>
        </Box>
      </Box>
    </div>
  );
}

export function MyStatusWidget() {
  const queryClient = useQueryClient();
  const overview = useQuery({
    queryKey: ["dashboard", "overview"],
    queryFn: () => fetchOverview(),
  });

  useEffect(() => {
    if (!overview.data) return;
    for (const section of sections) {
      const summary = overview.data[section.key];
      if (summary !== undefined) {
        queryClient.setQueryData(
          ["dashboard", "overview", section.key],
          summary,
        );
      }
    }
  }, [overview.data, queryClient]);

  return (
    <DashboardWidget
      headerSx={styles.myStatusHeader}
      isLoading={overview.isLoading}
      title={t.myStatus.heading()}
    >
      {overview.isLoading ? (
        <Box sx={styles.cards}>
          {sections.map((section) => (
            <StatusPanelShimmer
              key={section.key}
              label={section.title}
            />
          ))}
        </Box>
      ) : overview.isError ? (
        <Box
          sx={styles.state}
          role="alert"
        >
          <Paragraph>{t.myStatus.error()}</Paragraph>
          <Button
            label={t.myStatus.retry()}
            onClick={() => void overview.refetch()}
            variant="secondary"
          />
        </Box>
      ) : (
        <Box sx={styles.cards}>
          {sections.map((section) => (
            <StatusPanel
              key={section.key}
              section={section}
              initial={overview.data?.[section.key]}
            />
          ))}
        </Box>
      )}
    </DashboardWidget>
  );
}
