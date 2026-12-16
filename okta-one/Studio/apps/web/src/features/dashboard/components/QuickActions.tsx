"use client";

import { useRouter } from "next/navigation";
import {
  Box,
  Card,
  Heading3,
  Heading4,
  Paragraph,
} from "@okta/odyssey-react-mui";

import { dashboardTranslations as t } from "../translations";
import {
  QuickActionIcon,
  quickActionsStyles as styles,
} from "./QuickActions.styles";

const quickActions = [
  {
    description: t.createSkillDescription,
    icon: "/images/dashboard/create-coworker-skill.svg",
    route: "/coworker-skills/create",
    titleBreakAfter: 1,
    title: t.createSkillTitle,
  },
  {
    description: t.manageCollectionsDescription,
    icon: "/images/dashboard/manage-data-collections.svg",
    route: "/udp-rag?tab=collections",
    titleBreakAfter: 2,
    title: t.manageCollectionsTitle,
  },
  {
    description: t.createDataSourceDescription,
    icon: "/images/dashboard/create-data-source.svg",
    route: "/udp-rag/sources/new",
    titleBreakAfter: 2,
    title: t.createDataSourceTitle,
  },
  {
    description: t.testSkillDescription,
    icon: "/images/dashboard/test-coworker-skill.svg",
    route: "/play",
    titleBreakAfter: 2,
    title: t.testSkillTitle,
  },
] as const;

export function QuickActionsWidget() {
  const router = useRouter();

  return (
    <Box>
      <Box
        component="section"
        sx={styles.section}
      >
        <Heading3>{t.heading()}</Heading3>
        <Box sx={styles.grid}>
          {quickActions.map((action) => {
            const title = action.title();
            const titleWords = title.split(" ");

            return (
              <Card
                key={action.route}
                onClick={() => router.push(action.route)}
                variant="tile"
              >
                <Box sx={styles.cardContent}>
                  <Box sx={styles.cardText}>
                    <Heading4>
                      <span>
                        {titleWords.slice(0, action.titleBreakAfter).join(" ")}
                      </span>{" "}
                      <span>
                        {titleWords.slice(action.titleBreakAfter).join(" ")}
                      </span>
                    </Heading4>
                    <Paragraph color="textSecondary">
                      {action.description()}
                    </Paragraph>
                  </Box>
                  <QuickActionIcon
                    alt=""
                    src={action.icon}
                  />
                </Box>
              </Card>
            );
          })}
        </Box>
      </Box>
    </Box>
  );
}
