"use client";

import React from "react";
import { ArrowLeft, Sparkles, Layers, LoaderCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useSkills } from "@/features/skills/hooks/use-skills";
import type { Skill } from "@/features/skills/types";

interface SkillSelectionScreenProps {
  mode: "single-skill" | "skill-group";
  onSelect: (skillId: string, skillName: string) => void;
  onBack: () => void;
}

export function SkillSelectionScreen({
  mode,
  onSelect,
  onBack,
}: SkillSelectionScreenProps) {
  const { skills, loading, error } = useSkills();

  const isSingleSkill = mode === "single-skill";
  const title = isSingleSkill ? "Select a Coworker Skill" : "Select a Coworker";
  const description = isSingleSkill
    ? "Choose a coworker skill to chat with in isolation."
    : "Choose a coworker to chat with a group of related coworker skills.";
  const Icon = isSingleSkill ? Sparkles : Layers;

  const categories = React.useMemo(() => {
    const map = new Map<string, { id: string; name: string; count: number }>();
    for (const skill of skills) {
      const catId = skill.category_id || "uncategorized";
      const catName =
        skill.category_display_name || skill.category_name || "No coworker";
      const existing = map.get(catId);
      if (existing) {
        existing.count++;
      } else {
        map.set(catId, { id: catId, name: catName, count: 1 });
      }
    }
    return Array.from(map.values());
  }, [skills]);

  const items = isSingleSkill
    ? skills.filter((s) => s.is_enabled && !s.is_deleted)
    : categories;

  return (
    <div className="flex h-full w-full items-center justify-center">
      <div className="mx-auto max-w-2xl space-y-6 px-6">
        <div className="flex items-center gap-3">
          <Button
            variant="ghost"
            size="sm"
            onClick={onBack}
          >
            <ArrowLeft className="h-4 w-4" />
            Back
          </Button>
        </div>

        <div className="flex flex-col items-center gap-3 text-center">
          <div className="rounded-main flex h-12 w-12 items-center justify-center bg-[var(--ods-accent-50)] text-[var(--ods-accent-500)]">
            <Icon className="h-6 w-6" />
          </div>
          <h1 className="text-xl font-bold tracking-tight text-[var(--ods-neutral-900)]">
            {title}
          </h1>
          <p className="text-sm text-[var(--ods-neutral-600)]">{description}</p>
          <span className="rounded-full bg-[var(--ods-yellow-50)] px-3 py-1 text-xs font-semibold text-[var(--ods-yellow-600)]">
            Preview
          </span>
        </div>

        {loading && (
          <div className="flex items-center justify-center py-12">
            <LoaderCircle className="h-6 w-6 animate-spin text-[var(--ods-blue-500)]" />
          </div>
        )}

        {error && (
          <div className="rounded-main border border-[var(--ods-red-200)] bg-[var(--ods-red-50)] p-4 text-center text-sm text-[var(--ods-red-600)]">
            Failed to load coworker skills. Using mock mode without coworker
            skill selection.
            <Button
              variant="outline"
              size="sm"
              className="ml-3"
              onClick={() => onSelect("mock", "Mock Coworker Skill")}
            >
              Continue Anyway
            </Button>
          </div>
        )}

        {!loading && !error && items.length === 0 && (
          <div className="rounded-main border border-[var(--ods-neutral-200)] bg-[var(--ods-neutral-50)] p-6 text-center text-sm text-[var(--ods-neutral-600)]">
            No {isSingleSkill ? "coworker skills" : "coworkers"} found. You can
            still try the preview mode.
            <div className="mt-3">
              <Button
                variant="outline"
                size="sm"
                onClick={() => onSelect("mock", "Mock Coworker Skill")}
              >
                Continue with Mock
              </Button>
            </div>
          </div>
        )}

        {!loading && !error && items.length > 0 && (
          <div className="grid gap-3 sm:grid-cols-2">
            {items.map((item) => {
              const isSkill = "skill_id" in item;
              const id = isSkill
                ? (item as Skill).skill_id
                : (item as { id: string }).id;
              const name = isSkill
                ? (item as Skill).skill_name
                : (item as { name: string }).name;
              const desc = isSkill
                ? (item as Skill).skill_description
                : `${(item as { count: number }).count} coworker skill${(item as { count: number }).count !== 1 ? "s" : ""}`;

              return (
                <button
                  key={id}
                  onClick={() => onSelect(id, name)}
                  className="group rounded-outer shadow-ods-sm hover:shadow-ods-md flex flex-col gap-2 border border-[var(--ods-neutral-200)] bg-white p-4 text-left transition hover:border-[var(--ods-accent-500)]"
                >
                  <h3 className="text-sm font-semibold text-[var(--ods-neutral-900)]">
                    {name}
                  </h3>
                  <p className="line-clamp-2 text-xs text-[var(--ods-neutral-600)]">
                    {desc}
                  </p>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
