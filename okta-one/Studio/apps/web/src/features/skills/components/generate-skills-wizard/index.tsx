"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Box, Callout } from "@okta/odyssey-react-mui";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { createExpertAgentNewTranslations as t } from "@/features/skills/components/create-expert-agent-new/translations";
import { editExpertAgentStyles as styles } from "@/features/skills/components/edit-expert-agent-new/index.styles";
import { useCapabilityContext } from "@/providers/Capability";
import { Step1Input } from "./step-1-input";
import { Step2ReviewSkills } from "./step-2-skills";
import { Step3ReviewTools } from "./step-3-tools";
import { Step4Summary } from "./step-4-summary";
import { useSkills } from "../../hooks/use-skills";
import { apiClient } from "@/lib/apiClient";
import type { GeneratedSkill, GeneratedTool } from "../../types";

function StepIndicator({ currentStep }: { currentStep: number }) {
  const steps = [
    { n: 1, label: "Describe Requirements" },
    { n: 2, label: "Review Coworker Skills" },
    { n: 3, label: "Review Tools" },
    { n: 4, label: "Summary & Save" },
  ];

  return (
    <div className="mb-8 flex items-center gap-0">
      {steps.map((step, i) => (
        <div
          key={step.n}
          className="flex items-center"
        >
          <div
            className={`flex h-8 w-8 items-center justify-center rounded-full text-sm font-medium ${
              currentStep === step.n
                ? "bg-primary text-primary-foreground"
                : currentStep > step.n
                  ? "bg-primary/20 text-primary"
                  : "bg-muted text-muted-foreground"
            }`}
          >
            {step.n}
          </div>
          <span
            className={`ml-2 hidden text-sm sm:block ${currentStep === step.n ? "text-foreground font-medium" : "text-muted-foreground"}`}
          >
            {step.label}
          </span>
          {i < steps.length - 1 && (
            <div
              className={`mx-3 h-px w-12 ${currentStep > step.n ? "bg-primary" : "bg-border"}`}
            />
          )}
        </div>
      ))}
    </div>
  );
}

export function GenerateSkillsWizard() {
  const router = useRouter();
  const { skills: existingSkills } = useSkills();
  const categoriesQuery = apiClient.skills.useListCategories();
  const { canUsePolicy, isLoading: capabilityLoading } = useCapabilityContext();
  const canGenerate = canUsePolicy("skill:create");

  const [step, setStep] = useState<1 | 2 | 3 | 4>(1);
  const [generatedSkills, setGeneratedSkills] = useState<GeneratedSkill[]>([]);
  const [generatedTools, setGeneratedTools] = useState<GeneratedTool[]>([]);

  const handleDone = () => router.push("/coworker-skills");
  const handleCancel = () => router.push("/coworker-skills");

  if (capabilityLoading) {
    return (
      <Box
        data-testid="generate-skills-wizard-loading"
        sx={styles.pageFeedback}
      >
        <LoadingSpinner />
      </Box>
    );
  }

  if (!canGenerate) {
    return (
      <Box
        data-testid="generate-skills-wizard-permission-error"
        sx={styles.pageFeedback}
      >
        <Callout
          role="alert"
          severity="error"
          text={t.errors.permissionText()}
          title={t.errors.permissionTitle()}
        />
      </Box>
    );
  }

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-2xl font-semibold">Generate Coworker Skills</h1>
        <p className="text-muted-foreground mt-1 text-sm">
          Describe your requirements and let AI suggest the coworker skills you
          need.
        </p>
      </div>

      <StepIndicator currentStep={step} />

      {step === 1 && (
        <Step1Input
          onNext={(skills, tools) => {
            setGeneratedSkills(skills);
            setGeneratedTools(tools);
            setStep(2);
          }}
          onCancel={handleCancel}
        />
      )}

      {step === 2 && (
        <Step2ReviewSkills
          skills={generatedSkills}
          existingSkills={existingSkills}
          categories={categoriesQuery.data ?? []}
          onSkillsChange={setGeneratedSkills}
          onNext={() => setStep(3)}
          onBack={() => setStep(1)}
        />
      )}

      {step === 3 && (
        <Step3ReviewTools
          tools={generatedTools}
          skills={generatedSkills}
          onToolsChange={setGeneratedTools}
          onNext={() => setStep(4)}
          onBack={() => setStep(2)}
        />
      )}

      {step === 4 && (
        <Step4Summary
          skills={generatedSkills}
          tools={generatedTools}
          categories={categoriesQuery.data ?? []}
          onSubmit={handleDone}
          onBack={() => setStep(3)}
        />
      )}
    </div>
  );
}
