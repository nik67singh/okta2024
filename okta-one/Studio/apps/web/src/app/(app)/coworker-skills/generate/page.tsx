"use client";

import { GenerateSkillsWizard } from "@/features/skills/components/generate-skills-wizard";

import { Toaster } from "@/components/ui/sonner";

export default function GenerateSkillsPage() {
  return (
    <>
      <Toaster />

      <div className="container mx-auto max-w-5xl px-4 py-6">
        <GenerateSkillsWizard />
      </div>
    </>
  );
}
