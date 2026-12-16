"use client";

import { DismissibleCallout } from "@/components/common/feedback";
import { useRef, useState } from "react";
import { Box, Button, Paragraph, Tabs } from "@okta/odyssey-react-mui";
import { DetailPageTemplate } from "@/components/common/detail-page";
import { previewText as t } from "./translations";
import { previewStyles as styles } from "./ExperimentDetailPreview.styles";

const agents = [
  ["privacy", "93", "0%", "-", "-", "notScored"],
  ["partner", "68", "0%", "-", "-", "notScored"],
  ["legal-escalation", "37", "0%", "-", "-", "notScored"],
  ["product-marketing-ip", "160", "93.1%", "92%", "10%", "meetsTargets"],
  ["sales", "110", "99.1%", "85%", "9%", "meetsTargets"],
  ["public-sector", "32", "100%", "87%", "5%", "meetsTargets"],
] as const;
const metrics = [
  ["questions", "500", "acrossAgents"],
  ["routing", "64.0%", "routingTarget"],
  ["correctness", "88.5%", "correctnessTarget"],
  ["hallucination", "20%", "hallucinationTarget"],
] as const;

export function ExperimentDetailPreview() {
  const [innerTab, setInnerTab] = useState("agent-performance");
  const performanceRef = useRef<HTMLDivElement>(null);
  const showFailures = () => {
    setInnerTab("failure-modes");
    performanceRef.current?.scrollIntoView({ block: "nearest" });
    performanceRef.current?.focus();
  };
  const diagnostics = (
    <>
      <Box sx={styles.metrics}>
        {metrics.map(([label, value, hint]) => (
          <Box
            key={label}
            sx={styles.metric}
          >
            <p>{t(label)}</p>
            <p>
              <strong>{value}</strong>
            </p>
            <p className="text-muted-foreground">{t(hint)}</p>
          </Box>
        ))}
      </Box>
      <div
        ref={performanceRef}
        tabIndex={-1}
      >
        <Box sx={styles.performance}>
          <Tabs
            ariaLabel={t("performanceTabs")}
            value={innerTab}
            onChange={(_, value) => setInnerTab(String(value))}
            tabs={[
              {
                value: "agent-performance",
                label: t("agentPerformance"),
                notificationCount: 6,
                children: (
                  <>
                    <Paragraph>{t("targets")}</Paragraph>
                    <Box sx={styles.table}>
                      <table aria-label={t("agentPerformance")}>
                        <thead>
                          <tr>
                            {[
                              "agent",
                              "questions",
                              "routing",
                              "correctness",
                              "hallucination",
                              "readiness",
                            ].map((key) => (
                              <th
                                key={key}
                                scope="col"
                              >
                                {t(key)}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {agents.map(([name, ...values]) => (
                            <tr key={name}>
                              <th scope="row">{name}</th>
                              {values.map((value, index) => (
                                <td key={index}>
                                  {index === 4 ? t(value) : value}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </Box>
                    <Paragraph>{t("notScoredHint")}</Paragraph>
                  </>
                ),
              },
              {
                value: "failure-modes",
                label: t("failureModes"),
                children: <Paragraph>{t("failures")}</Paragraph>,
              },
            ]}
          />
        </Box>
      </div>
    </>
  );
  return (
    <DetailPageTemplate
      title="routing-eval-6skills-1786638601"
      metadata={t("metadata")}
      backLink={{ href: "/datasets", label: t("back") }}
      secondaryAction={
        <Button
          label={t("export")}
          variant="secondary"
          isDisabled
        />
      }
      primaryAction={
        <Button
          label={t("rerun")}
          variant="primary"
          isDisabled
        />
      }
      contentVariant="unframed"
      tabBasePath="/datasets/template-preview/experiment"
      tabsLabel={t("tabs")}
      tabs={[
        {
          id: "eval-diagnostics",
          label: t("diagnostics"),
          content: (
            <>
              <Box sx={styles.notice}>
                <DismissibleCallout
                  severity="warning"
                  role="status"
                  text={t("warning")}
                  linkText={t("viewDetails")}
                  onLinkClick={showFailures}
                />
              </Box>
              {diagnostics}
            </>
          ),
        },
        {
          id: "question-results",
          label: t("questionResults"),
          content: (
            <Box sx={styles.performance}>
              <Box sx={styles.table}>
                <table aria-label={t("questionResults")}>
                  <thead>
                    <tr>
                      <th scope="col">{t("question")}</th>
                      <th scope="col">{t("agent")}</th>
                      <th scope="col">{t("result")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>{t("sampleQuestion")}</td>
                      <td>sales</td>
                      <td>{t("meetsTargets")}</td>
                    </tr>
                  </tbody>
                </table>
              </Box>
            </Box>
          ),
        },
      ]}
    />
  );
}
