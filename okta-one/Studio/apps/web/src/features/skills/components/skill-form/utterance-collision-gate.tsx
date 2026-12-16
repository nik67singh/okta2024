"use client";

import { useCallback, useState } from "react";
import { toast } from "@/components/ui/toast";
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  apiClient,
  type CheckCollisionsResponse,
  type DescriptionCollisionMatch,
  type UtteranceCollisionMatch,
} from "@/lib/apiClient";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { AlertTriangle, CheckCircle2, Download } from "lucide-react";
import type { UtteranceItem } from "./utterances-section";

type EditedPayload = { skillDescription: string; utterances: UtteranceItem[] };

interface PendingPrompt {
  skillId?: string;
  skillName: string;
  skillDescription: string;
  utterances: UtteranceItem[];
  utteranceCollisions: UtteranceCollisionMatch[];
  descriptionCollisions: DescriptionCollisionMatch[];
  descriptionChecked: boolean;
  utterancesChecked: boolean;
  // Absent for a manual "just check" call (Review & Submit tab button) —
  // there's nothing to gate, so the dialog only needs a Close action, not
  // Save anyway / Go back. The dialog is read-only, so this always gets
  // back exactly what was checked.
  onConfirm?: (edited: EditedPayload) => void | Promise<void>;
}

// One row per collision, description and utterance matches combined into a
// single shape — this is what both the table and the CSV export render from.
interface CollisionRow {
  type: "Description" | "Utterance";
  yourText: string;
  matchedText: string;
  matchedSkill: string;
  similarityPct: number;
}

function toRows(pending: PendingPrompt | null): CollisionRow[] {
  if (!pending) return [];
  const descriptionRows: CollisionRow[] = pending.descriptionCollisions.map(
    (c) => ({
      type: "Description",
      yourText: pending.skillDescription,
      matchedText: "—",
      matchedSkill: c.matched_skill_name,
      similarityPct: Math.round(c.similarity * 100),
    }),
  );
  const utteranceRows: CollisionRow[] = pending.utteranceCollisions.map(
    (c) => ({
      type: "Utterance",
      yourText: c.utterance_text,
      matchedText: c.matched_utterance_text,
      matchedSkill: c.matched_skill_name,
      similarityPct: Math.round(c.similarity * 100),
    }),
  );
  // Worst offenders first, so the most actionable rows are visible without
  // scrolling even when there are a lot of them.
  return [...descriptionRows, ...utteranceRows].sort(
    (a, b) => b.similarityPct - a.similarityPct,
  );
}

function toCsv(rows: CollisionRow[]): string {
  // Prefix a leading apostrophe on values that could otherwise be read as a
  // formula by Excel/Sheets (=, +, -, @), and flatten newlines so a single
  // collision never spans multiple rows in the exported file.
  const escape = (value: string) => {
    const flattened = value.replace(/\r?\n/g, " ");
    const safe = /^[=+\-@]/.test(flattened) ? `'${flattened}` : flattened;
    return `"${safe.replace(/"/g, '""')}"`;
  };
  const header = [
    "Type",
    "Your text",
    "Matched text",
    "Matched skill",
    "Similarity %",
  ];
  const lines = rows.map((r) =>
    [
      escape(r.type),
      escape(r.yourText),
      escape(r.matchedText),
      escape(r.matchedSkill),
      String(r.similarityPct),
    ].join(","),
  );
  return [header.join(","), ...lines].join("\n");
}

function downloadCsv(rows: CollisionRow[], skillName: string) {
  const csv = toCsv(rows);
  const safeName = skillName.replace(/[^a-zA-Z0-9._-]+/g, "-") || "skill";
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `collision-check-${safeName}.csv`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  // Delay revoke so Safari has time to start the download.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function runCheck(params: {
  skillId?: string;
  skillName: string;
  skillDescription: string;
  utterances: UtteranceItem[];
}): Promise<CheckCollisionsResponse | null> {
  const humanUtterances = params.utterances
    .filter((u) => !u.synthetic)
    .map((u) => u.text);

  return apiClient.skills.checkCollisions({
    skill_id: params.skillId,
    skill_name: params.skillName,
    skill_description: params.skillDescription,
    utterances: humanUtterances,
  });
}

/**
 * Pre-save guard: checks the skill's current description + human-authored
 * utterances against every OTHER skill's stored embeddings (same fastembed
 * model the router uses, so a match here is a real routing collision).
 *
 * Runs ONCE at save time, not on every keystroke/add — collision checks are
 * an embedding + pgvector query per item, so batching them into one check
 * right before save avoids paying that cost while the user is still typing.
 *
 * A collision is a warning, not a hard block: some overlap is intentional
 * (e.g. two skills that should both catch a phrase but escalate
 * differently), so the gate surfaces what it found and lets the author
 * decide, matching the same check/confirm/proceed shape as useUdpToolGate.
 */
export function useUtteranceCollisionGate() {
  const [pending, setPending] = useState<PendingPrompt | null>(null);
  const [checking, setChecking] = useState(false);

  type CheckParams = {
    skillId?: string;
    skillName: string;
    skillDescription: string;
    utterances: UtteranceItem[];
  };

  // Pre-save gate: silent when clean (returns true, save proceeds with no
  // extra UI), only surfaces a dialog when something actually collides.
  const check = useCallback(
    async (
      params: CheckParams,
      proceed: (edited: EditedPayload) => void | Promise<void>,
    ): Promise<boolean> => {
      setChecking(true);
      try {
        const data = await runCheck(params);
        if (!data) return true; // fail open — network/HTTP error
        if (
          data.utterance_collisions.length === 0 &&
          data.description_collisions.length === 0
        ) {
          return true;
        }
        setPending({
          skillId: params.skillId,
          skillName: params.skillName,
          skillDescription: params.skillDescription,
          utterances: params.utterances,
          utteranceCollisions: data.utterance_collisions,
          descriptionCollisions: data.description_collisions,
          descriptionChecked: data.description_checked,
          utterancesChecked: data.utterances_checked,
          onConfirm: proceed,
        });
        return false;
      } catch {
        return true; // fail open — same reasoning as above
      } finally {
        setChecking(false);
      }
    },
    [],
  );

  // Manual "Check for collisions" button (Review & Submit tab): always shows
  // a result — including "checked, found nothing" per category — since an
  // author explicitly asking for a check should get an explicit answer, not
  // silence.
  const checkNow = useCallback(async (params: CheckParams) => {
    setChecking(true);
    try {
      const data = await runCheck(params);
      if (!data) {
        // Unlike the pre-save gate, a manual check has no save to fail open
        // for — tell the user the check itself failed rather than implying
        // "no collisions" when we don't actually know.
        toast.error("Couldn't check for collisions. Please try again.");
        return;
      }
      setPending({
        skillId: params.skillId,
        skillName: params.skillName,
        skillDescription: params.skillDescription,
        utterances: params.utterances,
        utteranceCollisions: data.utterance_collisions,
        descriptionCollisions: data.description_collisions,
        descriptionChecked: data.description_checked,
        utterancesChecked: data.utterances_checked,
      });
    } catch {
      toast.error("Couldn't check for collisions. Please try again.");
    } finally {
      setChecking(false);
    }
  }, []);

  const hasAnyCollision =
    !!pending &&
    (pending.descriptionCollisions.length > 0 ||
      pending.utteranceCollisions.length > 0);

  const rows = toRows(pending);

  const dialog = (
    <AlertDialog
      open={!!pending}
      onOpenChange={(o) => {
        if (!o) setPending(null);
      }}
    >
      <AlertDialogContent className="max-w-4xl sm:max-w-4xl">
        <AlertDialogHeader>
          <AlertDialogTitle
            className={
              hasAnyCollision
                ? "flex items-center gap-2 text-amber-800"
                : "flex items-center gap-2 text-emerald-800"
            }
          >
            {hasAnyCollision ? (
              <AlertTriangle className="h-5 w-5 text-amber-600" />
            ) : (
              <CheckCircle2 className="h-5 w-5 text-emerald-600" />
            )}
            {hasAnyCollision
              ? `Possible routing collision${rows.length > 1 ? ` (${rows.length})` : ""}`
              : "No collisions found"}
          </AlertDialogTitle>
          <AlertDialogDescription asChild>
            <div className="space-y-3 text-left">
              {hasAnyCollision ? (
                <p className="text-sm">
                  This looks similar to content already used by another expert
                  agent, which can cause the router to send matching questions
                  to the wrong one. Review the matches below, then go back and
                  edit the description or utterances on the form, or save
                  anyway.
                </p>
              ) : (
                <p className="text-muted-foreground text-sm">
                  {pending?.descriptionChecked || pending?.utterancesChecked
                    ? "Checked — no overlap with any other coworker skill."
                    : "Nothing to check yet — add a description and at least one utterance."}
                </p>
              )}

              {rows.length > 0 && (
                <div className="max-h-96 overflow-y-auto rounded-lg border">
                  <Table>
                    <TableHeader className="bg-muted/50 sticky top-0">
                      <TableRow>
                        <TableHead>Type</TableHead>
                        <TableHead>Your text</TableHead>
                        <TableHead>Collided text</TableHead>
                        <TableHead>Collided skill</TableHead>
                        <TableHead className="text-right">Similarity</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {rows.map((r, i) => (
                        <TableRow key={i}>
                          <TableCell>
                            <Badge variant="outline">{r.type}</Badge>
                          </TableCell>
                          <TableCell className="max-w-56 whitespace-normal">
                            {r.yourText}
                          </TableCell>
                          <TableCell className="max-w-56 whitespace-normal">
                            {r.matchedText}
                          </TableCell>
                          <TableCell className="font-medium">
                            {r.matchedSkill}
                          </TableCell>
                          <TableCell className="text-right">
                            <span
                              className={
                                r.similarityPct >= 90
                                  ? "font-semibold text-red-700"
                                  : "font-semibold text-amber-700"
                              }
                            >
                              {r.similarityPct}%
                            </span>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              )}
            </div>
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          {rows.length > 0 && (
            <Button
              type="button"
              variant="outline"
              onClick={() => downloadCsv(rows, pending?.skillName ?? "skill")}
            >
              <Download className="mr-1.5 h-3.5 w-3.5" />
              Download CSV
            </Button>
          )}
          {pending?.onConfirm ? (
            <>
              <Button
                type="button"
                variant="outline"
                onClick={() => setPending(null)}
              >
                Go back and edit
              </Button>
              <Button
                type="button"
                onClick={async () => {
                  const onConfirm = pending?.onConfirm;
                  const edited = pending && {
                    skillDescription: pending.skillDescription,
                    utterances: pending.utterances,
                  };
                  setPending(null);
                  if (onConfirm && edited) await onConfirm(edited);
                }}
              >
                Save anyway
              </Button>
            </>
          ) : (
            <Button
              type="button"
              onClick={() => setPending(null)}
            >
              Close
            </Button>
          )}
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );

  return {
    check,
    checkNow,
    checking,
    dialog,
  };
}
