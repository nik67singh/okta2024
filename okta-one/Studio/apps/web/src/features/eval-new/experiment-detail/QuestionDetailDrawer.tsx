"use client";

import { useId, useState, type ReactNode } from "react";
import MuiBox from "@mui/material/Box";
import {
  Accordion,
  Box,
  Button,
  Link,
  Paragraph,
  Status,
  Subordinate,
} from "@okta/odyssey-react-mui";
import {
  CheckCircleFilledIcon,
  CloseCircleFilledIcon,
  CopyIcon,
  InformationCircleFilledIcon,
} from "@okta/odyssey-react-mui/icons";
import { SubtitleDrawer } from "@/components/common/details-drawer/SubtitleDrawer";
import { toast } from "@/components/ui/toast";
import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import { questionStatus } from "./diagnostic-model";
import {
  checklistRows,
  detailsAsText,
  drawerTitle,
  evaluationSummary,
  hitlContextHeader,
  hitlMetadata,
  isHitlRun,
  type ChecklistKind,
  previewOf,
  REASON_PREVIEW_LENGTH,
  retrievedCitations,
  retrievedDocuments,
  retrievedSummary,
  routingDiagnostics,
  standardMetadata,
} from "./question-detail-model";
import { percent, resultText as t } from "./translations";
import { questionDrawerStyles as styles } from "./question-detail-drawer.styles";

async function copyText(text: string, onCopied?: () => void) {
  try {
    await navigator.clipboard.writeText(text);
    onCopied?.();
  } catch {
    toast.error(t("copyFailed"));
  }
}

function CopyButton({ label, text }: { label: string; text: string }) {
  return (
    <Button
      ariaLabel={label}
      label=""
      size="small"
      startIcon={<CopyIcon />}
      tooltipText={label}
      variant="floating"
      onClick={() => void copyText(text, () => toast.success(t("copied")))}
    />
  );
}

// One labelled fact in the grid under the summary.
function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Box sx={styles.fact}>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </Box>
  );
}

// An answer card: a cut-off preview, the whole text one click away, and a copy control.
function AnswerCard({
  title,
  text,
  isTwoTurn = false,
}: {
  title: string;
  text: string | null | undefined;
  isTwoTurn?: boolean;
}) {
  const [isOpen, setOpen] = useState(false);
  const bodyId = useId();
  const full = text?.trim() ?? "";
  const { text: preview, isCut } = previewOf(full);
  return (
    <MuiBox
      component="section"
      aria-label={title}
      sx={styles.card}
      data-two-turn={isTwoTurn || undefined}
    >
      <Box sx={styles.cardHeader}>
        <strong>{title}</strong>
        {full && (
          <CopyButton
            label={t("copyAnswer", { name: title })}
            text={full}
          />
        )}
      </Box>
      {full ? (
        <Box
          id={bodyId}
          sx={styles.cardBody}
        >
          {isOpen ? full : preview}
          {isCut && (
            <>
              {" "}
              <MuiBox
                component="button"
                type="button"
                sx={styles.viewToggle}
                // Tells a screen reader this opens and closes the text above it, and which state it
                // is in, so it is announced as a disclosure and not as an ordinary button.
                aria-expanded={isOpen}
                aria-controls={bodyId}
                onClick={() => setOpen((current) => !current)}
              >
                {isOpen ? t("viewLess") : t("viewAll")}
              </MuiBox>
            </>
          )}
        </Box>
      ) : (
        <Box sx={styles.cardBody}>{t("notRecorded")}</Box>
      )}
    </MuiBox>
  );
}

// Free text from the evaluator, kept as written: a line break is a line break. A long reason is cut
// off with "View More" under it, as in the design, so three sections do not push each other out of
// view.
function Reason({ text }: { text: string | null | undefined }) {
  const [isOpen, setOpen] = useState(false);
  const bodyId = useId();
  const full = text?.trim() ?? "";
  if (!full) return <Box sx={styles.reason}>{t("notRecorded")}</Box>;
  const { text: preview, isCut } = previewOf(full, REASON_PREVIEW_LENGTH);
  return (
    <Box>
      <Box
        id={bodyId}
        sx={styles.reason}
      >
        {isOpen ? full : preview}
      </Box>
      {isCut && (
        <MuiBox
          component="button"
          type="button"
          sx={styles.viewMore}
          aria-expanded={isOpen}
          aria-controls={bodyId}
          onClick={() => setOpen((current) => !current)}
        >
          {isOpen ? t("viewLess") : t("viewMore")}
        </MuiBox>
      )}
    </Box>
  );
}

const checklistIcons = {
  pass: <CheckCircleFilledIcon />,
  fail: <CloseCircleFilledIcon />,
  info: <InformationCircleFilledIcon />,
};

// A judge's reasoning as a checklist: each claim or criterion on its own line, with an icon AND a
// word for its verdict (never colour alone). The evaluator's own text stays one click away, and
// stands in for the checklist when there is none (older runs, or the structuring step failed).
function ReasonChecklist({
  row,
  kind,
  text,
}: {
  row: ExperimentResultRow;
  kind: ChecklistKind;
  text: string | null | undefined;
}) {
  const rows = checklistRows(row, kind);
  if (!rows) return <Reason text={text} />;
  return (
    <Box sx={styles.checklistGroup}>
      <MuiBox
        component="ul"
        sx={styles.checklist}
        aria-label={t(
          kind === "correctness"
            ? "checklistCorrectness"
            : "checklistHallucination",
        )}
      >
        {rows.map((item, position) => (
          <MuiBox
            component="li"
            key={`${position}|${item.label}`}
            sx={styles.checkItem}
            data-status={item.status}
          >
            {/* MUI's Box: Odyssey's drops aria-hidden, which would leave the icon announced. */}
            <MuiBox
              component="span"
              sx={styles.checkIcon}
              aria-hidden="true"
            >
              {checklistIcons[item.status]}
            </MuiBox>
            <Box sx={styles.checkText}>
              <span>
                <strong>{item.statusText}</strong> · {item.label}
              </span>
              {item.note && <Box sx={styles.checkNote}>{item.note}</Box>}
            </Box>
          </MuiBox>
        ))}
      </MuiBox>
      <Subordinate>{t("checklistNote")}</Subordinate>
      {text?.trim() && (
        <Accordion
          label={t("fullReasoning")}
          variant="borderless"
        >
          <Reason text={text} />
        </Accordion>
      )}
    </Box>
  );
}

export function QuestionDetailDrawer({
  index,
  row,
  experimentName,
  evalType,
  onClose,
}: {
  index: number;
  row: ExperimentResultRow | null;
  experimentName?: string;
  /** How the run was evaluated; a `hitl_2turn` run gets the 2-turn layout. */
  evalType?: string | null;
  onClose: () => void;
}) {
  const status = row ? questionStatus(row) : "unscored";
  const documents = row ? retrievedDocuments(row) : [];
  const isHitl = isHitlRun(evalType);
  const citations = row ? retrievedCitations(row) : [];
  return (
    <SubtitleDrawer
      isOpen={row !== null}
      title={row ? drawerTitle(index, row) : t("questionDetail")}
      titleAccessory={
        row ? (
          <Status
            // The same labels the table uses, so a question reads the same in both places.
            label={t(status)}
            severity={
              status === "success"
                ? "success"
                : status === "failed"
                  ? "error"
                  : "default"
            }
          />
        ) : undefined
      }
      subtitle={null}
      ariaLabel={t("close")}
      width="min(720px, 96vw)"
      hasDividers
      onClose={onClose}
      primaryCallToActionComponent={
        <Button
          label={t("close")}
          variant="primary"
          onClick={onClose}
        />
      }
      secondaryCallToActionComponent={
        row ? (
          <Button
            label={t("copyAllDetails")}
            variant="secondary"
            onClick={() =>
              void copyText(
                detailsAsText(index, row, experimentName, evalType),
                () => toast.success(t("copiedAllDetails")),
              )
            }
          />
        ) : undefined
      }
    >
      {row && (
        <Box sx={styles.content}>
          <section aria-label={t("evaluationSummary")}>
            <Box
              component="span"
              sx={styles.sectionLabel}
            >
              {t("evaluationSummary")}
            </Box>
            <Paragraph>{evaluationSummary(row, evalType)}</Paragraph>
          </section>
          <MuiBox
            component="dl"
            sx={styles.facts}
            aria-label={t("questionDetail")}
          >
            {isHitl ? (
              <>
                {hitlMetadata(row).map((metric) => (
                  <Fact
                    key={metric.label}
                    label={metric.label}
                  >
                    {metric.value}
                  </Fact>
                ))}
                <Fact label={t("experiment")}>
                  {experimentName || t("missing")}
                </Fact>
              </>
            ) : (
              <>
                <Fact label={t("threadId")}>
                  {row.thread_id ? (
                    <Box sx={styles.threadId}>
                      <span>{row.thread_id}</span>
                      <Button
                        ariaLabel={t("copyThreadId")}
                        label=""
                        size="small"
                        startIcon={<CopyIcon />}
                        tooltipText={t("copyThreadId")}
                        variant="floating"
                        onClick={() =>
                          void copyText(row.thread_id!, () =>
                            toast.success(t("copied")),
                          )
                        }
                      />
                    </Box>
                  ) : (
                    t("notRecorded")
                  )}
                </Fact>
                {standardMetadata(row).map((metric) => (
                  <Fact
                    key={metric.label}
                    label={metric.label}
                  >
                    {metric.value}
                  </Fact>
                ))}
              </>
            )}
          </MuiBox>
          {!isHitl && row.error?.trim() && (
            <section aria-label={t("errorLabel")}>
              <Box
                component="span"
                sx={styles.sectionLabel}
              >
                {t("errorLabel")}
              </Box>
              <Box sx={styles.errorText}>{row.error.trim()}</Box>
            </section>
          )}
          <section aria-label={t("userQuestion")}>
            <Box
              component="span"
              sx={styles.sectionLabel}
            >
              {t("userQuestion")}
            </Box>
            <Paragraph>{row.question || t("missing")}</Paragraph>
          </section>
          <section aria-label={t("answerSection")}>
            <Box
              component="span"
              sx={styles.sectionLabel}
            >
              {t("agentAnswer")}
            </Box>
            <Box sx={styles.cards}>
              <AnswerCard
                title={t("agentAnswer")}
                text={row.agent_answer}
              />
              {isHitl ? (
                <AnswerCard
                  title={t("followUp")}
                  text={row.followup_message}
                  isTwoTurn
                />
              ) : (
                <AnswerCard
                  title={t("reference")}
                  text={row.reference_answer}
                />
              )}
            </Box>
          </section>
          <Box sx={styles.accordions}>
            {isHitl ? (
              <Accordion label={t("recordedApprovalPrompt")}>
                <Reason text={row.hitl_response} />
              </Accordion>
            ) : (
              <>
                <Accordion
                  label={
                    row.correctness_score == null
                      ? t("correctnessReason")
                      : t("correctnessReasonScore", {
                          score: percent(row.correctness_score),
                        })
                  }
                >
                  <ReasonChecklist
                    row={row}
                    kind="correctness"
                    text={row.correctness_reason}
                  />
                </Accordion>
                <Accordion label={t("hallucinationReason")}>
                  <ReasonChecklist
                    row={row}
                    kind="hallucination"
                    text={row.hallucination_reason}
                  />
                </Accordion>
              </>
            )}
            {isHitl && (
              <Accordion label={t("routingDiagnostics")}>
                <MuiBox
                  component="dl"
                  sx={styles.facts}
                  aria-label={t("routingDiagnostics")}
                >
                  {routingDiagnostics(row).map((metric) => (
                    <Fact
                      key={metric.label}
                      label={metric.label}
                    >
                      {metric.value}
                    </Fact>
                  ))}
                </MuiBox>
              </Accordion>
            )}
            <Accordion
              label={
                isHitl
                  ? hitlContextHeader(row)
                  : documents.length
                    ? t("retrievedContextCount", {
                        summary: retrievedSummary(row),
                      })
                    : t("retrievedContext")
              }
            >
              {isHitl ? (
                <Box sx={styles.contextGroups}>
                  <section aria-label={t("citations")}>
                    <Box
                      component="span"
                      sx={styles.sectionLabel}
                    >
                      {t("citations")}
                    </Box>
                    {citations.length ? (
                      <MuiBox
                        component="ul"
                        sx={styles.linkList}
                      >
                        {citations.map((citation) => (
                          <li key={`${citation.title}|${citation.uri}`}>
                            {citation.uri ? (
                              <Link
                                href={citation.uri}
                                target="_blank"
                                rel="noopener noreferrer"
                              >
                                {citation.title}
                              </Link>
                            ) : (
                              citation.title
                            )}
                          </li>
                        ))}
                      </MuiBox>
                    ) : (
                      <Reason text={null} />
                    )}
                  </section>
                  <section aria-label={t("sourceDocuments")}>
                    <Box
                      component="span"
                      sx={styles.sectionLabel}
                    >
                      {t("sourceDocuments")}
                    </Box>
                    {documents.length ? (
                      <MuiBox
                        component="ul"
                        sx={styles.linkList}
                      >
                        {documents.map((doc, position) => (
                          <li key={`${doc.title}|${doc.uri}`}>
                            {doc.uri ? (
                              <Link
                                href={doc.uri}
                                target="_blank"
                                rel="noopener noreferrer"
                              >
                                {`[${position + 1}] ${doc.title}`}
                              </Link>
                            ) : (
                              `[${position + 1}] ${doc.title}`
                            )}
                          </li>
                        ))}
                      </MuiBox>
                    ) : (
                      <Reason text={null} />
                    )}
                  </section>
                </Box>
              ) : documents.length ? (
                <MuiBox
                  component="ul"
                  sx={styles.documents}
                  aria-label={t("retrievedContext")}
                >
                  {documents.map((doc) => (
                    <li key={`${doc.title}|${doc.uri}`}>
                      {doc.uri ? (
                        <Link
                          href={doc.uri}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          {doc.title}
                        </Link>
                      ) : (
                        <strong>{doc.title}</strong>
                      )}
                      <Box sx={styles.excerpt}>
                        {doc.excerpt || t("noExcerpt")}
                      </Box>
                    </li>
                  ))}
                </MuiBox>
              ) : (
                <Reason text={null} />
              )}
            </Accordion>
          </Box>
        </Box>
      )}
    </SubtitleDrawer>
  );
}
