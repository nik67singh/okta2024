"use client";

import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { useConfigStore } from "@/features/chat/hooks/use-config-store";
import { cn } from "@/lib/utils";
import _ from "lodash";
import { ConfigurableFieldMCPMetadata } from "@/types/configurable";

interface ConfigFieldToolProps {
  id: string;
  label: string;
  description?: string;
  agentId: string;
  className?: string;
  toolId: string;
  value?: any;
  setValue?: (value: any) => void;
}

export function ConfigFieldTool({
  id,
  label,
  description,
  agentId,
  className,
  toolId,
  value: externalValue,
  setValue: externalSetValue,
}: ConfigFieldToolProps) {
  const store = useConfigStore();
  const actualAgentId = `${agentId}:selected-tools`;

  const isExternallyManaged = externalSetValue !== undefined;

  const defaults = (
    isExternallyManaged
      ? externalValue
      : store.configsByAgentId[actualAgentId]?.[toolId]
  ) as ConfigurableFieldMCPMetadata["default"] | undefined;

  if (!defaults) {
    return null;
  }

  // Ensure tools is an array before using .some()
  const checked = Array.isArray(defaults.tools)
    ? defaults.tools.some((t) => t === label)
    : false;

  const handleCheckedChange = (checked: boolean) => {
    const currentTools = Array.isArray(defaults.tools) ? defaults.tools : [];

    const newValue = checked
      ? {
          ...defaults,
          // Remove duplicates
          tools: Array.from(new Set<string>([...currentTools, label])),
        }
      : {
          ...defaults,
          tools: currentTools.filter((t) => t !== label),
        };

    if (isExternallyManaged) {
      externalSetValue(newValue);
      return;
    }

    store.updateConfig(actualAgentId, toolId, newValue);
  };

  return (
    <div className={cn("w-full space-y-2", className)}>
      <div className="flex items-center justify-between">
        <Label
          htmlFor={id}
          className="text-sm font-medium"
        >
          {_.startCase(label)}
        </Label>
        <Switch
          id={id}
          checked={checked}
          onCheckedChange={handleCheckedChange}
        />
      </div>

      {description && (
        <p className="text-xs whitespace-pre-line text-gray-500">
          {description}
        </p>
      )}
    </div>
  );
}
