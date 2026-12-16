"use client";

import React, { useState, useCallback } from "react";
import { useQueryState } from "nuqs";
import { MessageCircle, Sparkles, Layers, Bot } from "lucide-react";
import { ChatMode } from "@/types/chat-mode";
import { LegacyAgentModal } from "./legacy-agent-modal";

interface ModeCard {
  id: ChatMode;
  label: string;
  description: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
  color: string;
  hoverBorder: string;
  iconBg: string;
  iconColor: string;
  linkColor: string;
}

const MODES: ModeCard[] = [
  {
    id: "okta-one",
    label: "Chat with Dex",
    description:
      "Talk to Dex — your unified AI assistant with access to all active coworker skills and tools.",
    icon: MessageCircle,
    color: "blue",
    hoverBorder: "hover:border-[var(--ods-blue-300)]",
    iconBg: "bg-[var(--ods-blue-50)]",
    iconColor: "text-[var(--ods-blue-500)]",
    linkColor: "text-[var(--ods-blue-600)]",
  },
  {
    id: "single-skill",
    label: "Chat with a Coworker Skill",
    description:
      "Test a single coworker skill in isolation — great for development and debugging.",
    icon: Sparkles,
    badge: "Preview",
    color: "accent",
    hoverBorder: "hover:border-[var(--ods-accent-500)]",
    iconBg: "bg-[var(--ods-accent-50)]",
    iconColor: "text-[var(--ods-accent-500)]",
    linkColor: "text-[var(--ods-accent-500)]",
  },
  {
    id: "skill-group",
    label: "Chat with a Coworker Skill Group",
    description:
      "Test a coordinated group of coworker skills working together — validate routing and handoff logic.",
    icon: Layers,
    badge: "Preview",
    color: "green",
    hoverBorder: "hover:border-[var(--ods-green-500)]",
    iconBg: "bg-[var(--ods-green-50)]",
    iconColor: "text-[var(--ods-green-500)]",
    linkColor: "text-[var(--ods-green-600)]",
  },
  {
    id: "legacy-agent",
    label: "Chat with Legacy Agent",
    description:
      "Connect to an agent on a different deployment — provide your own URL and agent ID.",
    icon: Bot,
    color: "neutral",
    hoverBorder: "hover:border-[var(--ods-neutral-500)]",
    iconBg: "bg-[var(--ods-neutral-100)]",
    iconColor: "text-[var(--ods-neutral-600)]",
    linkColor: "text-[var(--ods-neutral-700)]",
  },
];

export function ChatModeLanding() {
  const [, setMode] = useQueryState("mode");
  const [, setLegacyUrl] = useQueryState("legacyUrl");
  const [, setLegacyAgentId] = useQueryState("legacyAgentId");
  const [legacyModalOpen, setLegacyModalOpen] = useState(false);

  const envLegacyUrl = process.env.NEXT_PUBLIC_LEGACY_DEPLOYMENT_URL || "";

  const handleModeSelect = useCallback(
    (mode: ChatMode) => {
      if (mode === "legacy-agent") {
        if (envLegacyUrl) {
          setMode("legacy-agent");
        } else {
          setLegacyModalOpen(true);
        }
        return;
      }
      setMode(mode);
    },
    [setMode, envLegacyUrl],
  );

  const handleLegacyConnect = useCallback(
    (deploymentUrl: string, agentId: string) => {
      setMode("legacy-agent");
      setLegacyUrl(deploymentUrl);
      setLegacyAgentId(agentId);
    },
    [setMode, setLegacyUrl, setLegacyAgentId],
  );

  return (
    <div className="flex h-full w-full items-center justify-center">
      <div className="mx-auto max-w-2xl space-y-8 px-6">
        <div className="flex flex-col items-center gap-3 text-center">
          <div className="rounded-main flex h-12 w-12 items-center justify-center bg-[var(--ods-blue-500)] text-base font-extrabold text-white">
            O1
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--ods-neutral-900)]">
            Okta One Studio
          </h1>
          <p className="text-sm text-[var(--ods-neutral-600)]">
            Choose a chat mode to get started.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          {MODES.map((mode) => (
            <button
              key={mode.id}
              onClick={() => handleModeSelect(mode.id)}
              className={`group rounded-outer shadow-ods-sm hover:shadow-ods-md flex flex-col gap-3 border border-[var(--ods-neutral-200)] bg-white p-5 text-left transition ${mode.hoverBorder}`}
            >
              <div className="flex items-center gap-3">
                <div
                  className={`rounded-main flex h-10 w-10 items-center justify-center ${mode.iconBg} ${mode.iconColor}`}
                >
                  <mode.icon className="h-5 w-5" />
                </div>
                {mode.badge && (
                  <span className="rounded-full bg-[var(--ods-yellow-50)] px-2 py-0.5 text-[10px] font-semibold tracking-wide text-[var(--ods-yellow-600)] uppercase">
                    {mode.badge}
                  </span>
                )}
              </div>
              <div>
                <h3 className="text-sm font-semibold text-[var(--ods-neutral-900)]">
                  {mode.label}
                </h3>
                <p className="mt-1 text-xs text-[var(--ods-neutral-600)]">
                  {mode.description}
                </p>
              </div>
            </button>
          ))}
        </div>
      </div>

      <LegacyAgentModal
        open={legacyModalOpen}
        onOpenChange={setLegacyModalOpen}
        onConnect={handleLegacyConnect}
      />
    </div>
  );
}
