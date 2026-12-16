"use client";

import { useState } from "react";
import { UseFormReturn } from "react-hook-form";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import { Loader2, Wand2, X, Plus, ClipboardPaste, Trash2 } from "lucide-react";
import { toast } from "@/components/ui/toast";
import type { SkillFormValues } from "./types";
import { useAiStream } from "@/hooks/use-ai-stream";
import { AiThinkingPanel } from "@/components/ui/ai-thinking-panel";

export interface UtteranceItem {
  text: string;
  synthetic: boolean;
}

interface Props {
  form: UseFormReturn<SkillFormValues>;
  utterances: UtteranceItem[];
  onChange: (utterances: UtteranceItem[]) => void;
}

export function UtterancesSection({ form, utterances, onChange }: Props) {
  const [input, setInput] = useState("");
  const [showBulk, setShowBulk] = useState(false);
  const [bulkText, setBulkText] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const { state: generateState, run: runGenerate } = useAiStream();
  const generating =
    generateState.phase === "thinking" || generateState.phase === "answering";

  const add = () => {
    const text = input.trim();
    if (!text) return;
    if (utterances.some((u) => u.text.toLowerCase() === text.toLowerCase()))
      return;
    onChange([...utterances, { text, synthetic: false }]);
    setInput("");
  };

  const addBulk = () => {
    const lines = bulkText
      .split("\n")
      .map((l) => l.replace(/^["',\s]+|["',\s]+$/g, "").trim())
      .filter(Boolean);
    if (lines.length === 0) return;
    const existing = new Set(utterances.map((u) => u.text.toLowerCase()));
    const newOnes = lines
      .filter((l) => !existing.has(l.toLowerCase()))
      .map((l) => ({ text: l, synthetic: false }));
    onChange([...utterances, ...newOnes]);
    toast.success(
      `Added ${newOnes.length} utterances (${lines.length - newOnes.length} duplicates skipped).`,
    );
    setBulkText("");
    setShowBulk(false);
  };

  const remove = (index: number) => {
    onChange(utterances.filter((_, i) => i !== index));
    setSelected((prev) => {
      if (prev.size === 0) return prev;
      const next = new Set<number>();
      for (const i of prev) {
        if (i === index) continue;
        next.add(i > index ? i - 1 : i);
      }
      return next;
    });
  };

  const toggleSelected = (index: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  };

  const allSelected =
    utterances.length > 0 && selected.size === utterances.length;
  const someSelected = selected.size > 0 && !allSelected;

  const toggleSelectAll = () => {
    setSelected(allSelected ? new Set() : new Set(utterances.map((_, i) => i)));
  };

  const removeSelected = () => {
    const count = selected.size;
    onChange(utterances.filter((_, i) => !selected.has(i)));
    setSelected(new Set());
    toast.success(`Deleted ${count} utterance${count === 1 ? "" : "s"}.`);
  };

  const generate = () => {
    const { skill_name, skill_description } = form.getValues();
    if (!skill_name || !skill_description) {
      toast.error(
        "Fill in Coworker Skill Name and Description on the Details tab first.",
      );
      return;
    }
    runGenerate(
      "/api/fastapi/expert-agents/generate-utterances/stream",
      {
        skill_name,
        skill_description,
        existing_utterances: utterances.map((u) => u.text),
      },
      (result) => {
        const data = result as { utterances: string[] };
        const existing = new Set(utterances.map((u) => u.text.toLowerCase()));
        const newOnes = (data.utterances ?? [])
          .filter((t) => t && !existing.has(t.toLowerCase()))
          .map((t) => ({ text: t, synthetic: true }));
        onChange([...utterances, ...newOnes]);
        toast.success(`Generated ${newOnes.length} utterances.`);
      },
    );
  };

  const humanCount = utterances.filter((u) => !u.synthetic).length;
  const aiCount = utterances.filter((u) => u.synthetic).length;

  return (
    <div className="space-y-5 py-4">
      <div>
        <h3 className="text-sm font-semibold">Sample Utterances</h3>
        <p className="text-muted-foreground mt-1 text-xs">
          Example messages users would send to trigger this coworker skill. The
          routing engine uses these to learn what belongs here.
          <br />
          <span className="font-medium">Tip:</span> Aim for 10-15 varied
          examples. If you leave this empty, AI will auto-generate 12 on save.
        </p>
      </div>

      {/* Stats */}
      <div className="flex gap-3 text-xs">
        <span className="text-muted-foreground">
          <span className="text-foreground font-semibold">
            {utterances.length}
          </span>{" "}
          total
        </span>
        <span className="text-muted-foreground">
          <span className="text-foreground font-semibold">{humanCount}</span>{" "}
          human
        </span>
        <span className="text-muted-foreground">
          <span className="text-foreground font-semibold">{aiCount}</span>{" "}
          AI-generated
        </span>
      </div>

      {/* Input row */}
      <div className="flex gap-2">
        <Input
          placeholder='e.g. "How do I check my leave balance?"'
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
        />
        <Button
          type="button"
          variant="outline"
          onClick={add}
          disabled={!input.trim()}
        >
          <Plus className="h-4 w-4" />
        </Button>
        <Button
          type="button"
          variant="outline"
          onClick={generate}
          disabled={generating}
          className="shrink-0"
        >
          {generating ? (
            <>
              <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
              Generating...
            </>
          ) : (
            <>
              <Wand2 className="mr-1.5 h-4 w-4" />
              Generate with AI
            </>
          )}
        </Button>
      </div>

      <AiThinkingPanel state={generateState} />

      {/* Bulk Add toggle + textarea */}
      {!showBulk ? (
        <button
          type="button"
          onClick={() => setShowBulk(true)}
          className="text-muted-foreground hover:text-foreground flex items-center gap-1 text-xs"
        >
          <ClipboardPaste className="h-3.5 w-3.5" />
          Bulk add (paste multiple)
        </button>
      ) : (
        <div className="bg-muted/20 space-y-2 rounded-lg border p-3">
          <p className="text-muted-foreground text-xs">
            Paste multiple utterances — one per line. Quotes and trailing commas
            are auto-stripped.
          </p>
          <Textarea
            placeholder={`sanctions screening\ndenied party check\nWhat's the preapproval threshold for gifts?`}
            value={bulkText}
            onChange={(e) => setBulkText(e.target.value)}
            rows={6}
            className="text-sm"
          />
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              onClick={addBulk}
              disabled={!bulkText.trim()}
            >
              <Plus className="mr-1 h-3.5 w-3.5" />
              Add {bulkText.split("\n").filter((l) => l.trim()).length}{" "}
              utterances
            </Button>
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={() => {
                setShowBulk(false);
                setBulkText("");
              }}
            >
              Cancel
            </Button>
          </div>
        </div>
      )}

      {/* Chips */}
      {utterances.length > 0 ? (
        <div className="space-y-2">
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-1.5 text-xs">
              <Checkbox
                checked={
                  allSelected ? true : someSelected ? "indeterminate" : false
                }
                onCheckedChange={toggleSelectAll}
              />
              <span
                className="text-muted-foreground cursor-pointer"
                onClick={toggleSelectAll}
              >
                Select all
              </span>
            </div>
            {selected.size > 0 && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={removeSelected}
                className="text-destructive hover:text-destructive h-7"
              >
                <Trash2 className="mr-1.5 h-3.5 w-3.5" />
                Delete selected ({selected.size})
              </Button>
            )}
          </div>

          <div className="bg-muted/30 flex max-h-64 flex-wrap gap-2 overflow-y-auto rounded-lg border p-3">
            {utterances.map((u, i) => (
              <Badge
                key={i}
                variant="secondary"
                className={`flex max-w-full items-center gap-1 py-1 pr-1.5 pl-2.5 text-xs font-normal ${
                  u.synthetic
                    ? "border-border text-muted-foreground border border-dashed"
                    : "border-border border"
                }`}
              >
                <Checkbox
                  checked={selected.has(i)}
                  onCheckedChange={() => toggleSelected(i)}
                  className="mr-0.5 shrink-0"
                />
                <span
                  className="max-w-[320px] truncate"
                  title={u.text}
                >
                  {u.text}
                </span>
                {u.synthetic && (
                  <span className="shrink-0 text-[10px] opacity-50">AI</span>
                )}
                <button
                  type="button"
                  onClick={() => remove(i)}
                  className="hover:text-destructive ml-0.5 shrink-0 rounded"
                >
                  <X className="h-3 w-3" />
                </button>
              </Badge>
            ))}
          </div>
        </div>
      ) : (
        <div className="text-muted-foreground rounded-lg border border-dashed p-6 text-center text-sm">
          No utterances yet.{" "}
          <button
            type="button"
            onClick={generate}
            className="hover:text-foreground underline"
            disabled={generating}
          >
            Generate with AI
          </button>{" "}
          or type one above.
        </div>
      )}
    </div>
  );
}
