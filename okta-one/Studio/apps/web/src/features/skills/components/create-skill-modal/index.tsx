"use client";

import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Badge } from "@/components/ui/badge";
import { Loader2, Wand2, X, Plus, ClipboardPaste } from "lucide-react";
import { toast } from "@/components/ui/toast";
import { API_ENDPOINTS } from "@/lib/api-config";
import type { Skill } from "../../types";

interface FormValues {
  skill_name: string;
  skill_description: string;
  system_prompt_name: string;
  priority: number;
}

interface Props {
  open: boolean;
  skill?: Skill | null;
  onClose: () => void;
  onSuccess: () => void;
}

export default function CreateSkillModal({
  open,
  skill,
  onClose,
  onSuccess,
}: Props) {
  const isEditMode = !!skill;

  // Utterance state — managed outside react-hook-form
  const [utterances, setUtterances] = useState<
    { text: string; synthetic: boolean }[]
  >([]);
  const [newUtteranceInput, setNewUtteranceInput] = useState("");
  const [generatingUtterances, setGeneratingUtterances] = useState(false);
  const [showBulkAdd, setShowBulkAdd] = useState(false);
  const [bulkAddText, setBulkAddText] = useState("");

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    defaultValues: {
      priority: 0,
    },
  });

  // Pre-fill everything when editing
  useEffect(() => {
    if (skill) {
      reset({
        skill_name: skill.skill_name,
        skill_description: skill.skill_description,
        system_prompt_name: skill.system_prompt_name ?? "",
        priority: skill.priority,
      });
      setUtterances(
        (skill.utterances ?? []).map((u) => ({
          text: u.utterance_text,
          synthetic: u.is_synthetic,
        })),
      );
    } else {
      reset({
        priority: 0,
        skill_name: "",
        skill_description: "",
        system_prompt_name: "",
      });
      setUtterances([]);
    }
    setNewUtteranceInput("");
  }, [skill, open, reset]);

  const addUtterance = () => {
    const text = newUtteranceInput.trim();
    if (!text) return;
    if (utterances.some((u) => u.text.toLowerCase() === text.toLowerCase()))
      return;
    setUtterances((prev) => [...prev, { text, synthetic: false }]);
    setNewUtteranceInput("");
  };

  const removeUtterance = (index: number) => {
    setUtterances((prev) => prev.filter((_, i) => i !== index));
  };

  const addBulkUtterances = () => {
    const lines = bulkAddText
      .split("\n")
      .map((l) => l.replace(/^["',\s]+|["',\s]+$/g, "").trim())
      .filter(Boolean);
    if (lines.length === 0) return;
    const existing = new Set(utterances.map((u) => u.text.toLowerCase()));
    const newOnes = lines
      .filter((l) => !existing.has(l.toLowerCase()))
      .map((l) => ({ text: l, synthetic: false }));
    setUtterances((prev) => [...prev, ...newOnes]);
    toast.success(
      `Added ${newOnes.length} utterances (${lines.length - newOnes.length} duplicates skipped).`,
    );
    setBulkAddText("");
    setShowBulkAdd(false);
  };

  const handleGenerateUtterances = async () => {
    const name = watch("skill_name");
    const description = watch("skill_description");
    if (!name || !description) {
      toast.error("Fill in Coworker Skill Name and Description first.");
      return;
    }
    setGeneratingUtterances(true);
    try {
      const res = await fetch(
        "/api/fastapi/expert-agents/generate-utterances",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            skill_name: name,
            skill_description: description,
            existing_utterances: utterances.map((u) => u.text),
          }),
        },
      );
      if (!res.ok) throw new Error("Generation failed");
      const data = await res.json();
      const generated: string[] = data.utterances ?? [];
      const existingTexts = new Set(
        utterances.map((u) => u.text.toLowerCase()),
      );
      const newOnes = generated
        .filter((t) => t && !existingTexts.has(t.toLowerCase()))
        .map((t) => ({ text: t, synthetic: true }));
      setUtterances((prev) => [...prev, ...newOnes]);
      toast.success(`Added ${newOnes.length} AI-generated utterances.`);
    } catch {
      toast.error("Failed to generate utterances.");
    } finally {
      setGeneratingUtterances(false);
    }
  };

  const onSubmit = async (data: FormValues) => {
    try {
      const url = isEditMode
        ? `/api/fastapi/expert-agents/${skill!.skill_id}`
        : API_ENDPOINTS.skills;
      const method = isEditMode ? "PUT" : "POST";

      const payload = {
        ...data,
        // Send human-written utterances only; backend auto-tops-up with AI ones
        utterances: utterances.filter((u) => !u.synthetic).map((u) => u.text),
      };

      const res = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error("Failed to save coworker skill");

      toast.success(
        isEditMode ? "Coworker Skill updated." : "Coworker Skill created.",
      );
      onSuccess();
    } catch (e) {
      toast.error("Failed to save coworker skill.", {
        description: e instanceof Error ? e.message : "Unknown error",
        richColors: true,
      });
    }
  };

  const skillName = watch("skill_name");
  const skillDesc = watch("skill_description");

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => !v && onClose()}
    >
      {/* Wider: max-w-4xl, taller: max-h-[92vh] */}
      <DialogContent className="max-h-[92vh] w-[95vw] max-w-4xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {isEditMode ? "Edit Coworker Skill" : "Create Coworker Skill"}
          </DialogTitle>
        </DialogHeader>

        <form
          onSubmit={handleSubmit(onSubmit)}
          className="space-y-6 pt-1"
        >
          {/* ── Row 1: Name + Type side-by-side ── */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label htmlFor="skill_name">
                Coworker Skill Name <span className="text-destructive">*</span>
              </Label>
              <Input
                id="skill_name"
                placeholder="e.g., leave-policy"
                className="mt-1"
                {...register("skill_name", {
                  required: "Coworker skill name is required",
                })}
              />
              {errors.skill_name && (
                <p className="text-destructive mt-1 text-xs">
                  {errors.skill_name.message}
                </p>
              )}
            </div>
          </div>

          {/* ── Description (full width) ── */}
          <div>
            <Label htmlFor="skill_description">
              Description <span className="text-destructive">*</span>
            </Label>
            <Textarea
              id="skill_description"
              rows={2}
              placeholder="1-2 sentences describing what this coworker skill handles. This is used by the routing system."
              className="mt-1"
              {...register("skill_description", {
                required: "Description is required",
              })}
            />
          </div>

          <Separator />

          {/* ── Row 2: Config fields side-by-side ── */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label htmlFor="system_prompt_name">System Prompt Name</Label>
              <Input
                id="system_prompt_name"
                placeholder="e.g., leave-policy-v2"
                className="mt-1"
                {...register("system_prompt_name")}
              />
            </div>
          </div>

          <Separator />

          {/* ── Utterances section ── */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <Label className="text-sm font-semibold">
                  Sample Utterances
                  <span className="text-muted-foreground ml-2 text-xs font-normal">
                    ({utterances.length} total)
                  </span>
                </Label>
                <p className="text-muted-foreground mt-0.5 text-xs">
                  Example messages users would send to this coworker skill. Used
                  for routing.
                  {isEditMode
                    ? " AI will auto-top-up to 12 on save."
                    : " Leave empty to fully auto-generate 12."}
                </p>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleGenerateUtterances}
                disabled={generatingUtterances || !skillName || !skillDesc}
              >
                {generatingUtterances ? (
                  <>
                    <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                    Generating...
                  </>
                ) : (
                  <>
                    <Wand2 className="mr-1.5 h-3.5 w-3.5" />
                    Generate with AI
                  </>
                )}
              </Button>
            </div>

            {/* Manual input */}
            <div className="flex gap-2">
              <Input
                placeholder="Type an utterance and press Enter or Add"
                value={newUtteranceInput}
                onChange={(e) => setNewUtteranceInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addUtterance();
                  }
                }}
                className="text-sm"
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={addUtterance}
                disabled={!newUtteranceInput.trim()}
              >
                <Plus className="h-3.5 w-3.5" />
              </Button>
            </div>

            {/* Bulk add */}
            {!showBulkAdd ? (
              <button
                type="button"
                onClick={() => setShowBulkAdd(true)}
                className="text-muted-foreground hover:text-foreground flex items-center gap-1 text-xs"
              >
                <ClipboardPaste className="h-3.5 w-3.5" />
                Bulk add (paste multiple)
              </button>
            ) : (
              <div className="bg-muted/20 space-y-2 rounded-lg border p-3">
                <p className="text-muted-foreground text-xs">
                  Paste multiple utterances — one per line. Quotes and commas
                  are auto-stripped.
                </p>
                <Textarea
                  placeholder={`sanctions screening\ndenied party check\nWhat's the preapproval threshold?`}
                  value={bulkAddText}
                  onChange={(e) => setBulkAddText(e.target.value)}
                  rows={5}
                  className="text-sm"
                />
                <div className="flex gap-2">
                  <Button
                    type="button"
                    size="sm"
                    onClick={addBulkUtterances}
                    disabled={!bulkAddText.trim()}
                  >
                    <Plus className="mr-1 h-3.5 w-3.5" />
                    Add {
                      bulkAddText.split("\n").filter((l) => l.trim()).length
                    }{" "}
                    utterances
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      setShowBulkAdd(false);
                      setBulkAddText("");
                    }}
                  >
                    Cancel
                  </Button>
                </div>
              </div>
            )}

            {/* Utterance chips */}
            {utterances.length > 0 && (
              <div className="bg-muted/30 flex max-h-52 flex-wrap gap-2 overflow-y-auto rounded-md border p-3">
                {utterances.map((u, i) => (
                  <Badge
                    key={i}
                    variant="secondary"
                    className={`flex max-w-full items-center gap-1 pr-1 text-xs ${
                      u.synthetic
                        ? "border-muted-foreground/40 text-muted-foreground border border-dashed"
                        : ""
                    }`}
                  >
                    <span
                      className="max-w-[280px] truncate"
                      title={u.text}
                    >
                      {u.text}
                    </span>
                    {u.synthetic && (
                      <span className="text-muted-foreground/60 mr-0.5 shrink-0 text-[10px]">
                        (AI)
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={() => removeUtterance(i)}
                      className="hover:text-destructive ml-0.5 shrink-0"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </Badge>
                ))}
              </div>
            )}

            {utterances.length === 0 && (
              <p className="text-muted-foreground px-1 text-xs italic">
                No utterances yet — AI will auto-generate 12 when you save.
              </p>
            )}
          </div>

          <DialogFooter className="pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              disabled={isSubmitting || generatingUtterances}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={isSubmitting || generatingUtterances}
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  {isEditMode ? "Saving..." : "Creating..."}
                </>
              ) : isEditMode ? (
                "Save Changes"
              ) : (
                "Create Coworker Skill"
              )}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
