"use client";

import { useState } from "react";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Label } from "@/components/ui/label";
import { useConfigStore } from "@/features/chat/hooks/use-config-store";
import { AlertCircle } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import _ from "lodash";
import { cn } from "@/lib/utils";

interface Option {
  label: string;
  value: string;
}

interface ConfigFieldProps {
  id: string;
  label: string;
  type:
    "text" | "textarea" | "number" | "switch" | "slider" | "select" | "json";
  description?: string;
  placeholder?: string;
  options?: Option[];
  min?: number;
  max?: number;
  step?: number;
  className?: string;
  // Optional props for external state management
  value?: any;
  setValue?: (value: any) => void;
  agentId: string;
}

export function ConfigField({
  id,
  label,
  type,
  description,
  placeholder,
  options,
  min = 0,
  max = 100,
  step = 1,
  className,
  value: externalValue,
  setValue: externalSetValue,
  agentId,
}: ConfigFieldProps) {
  const [jsonError, setJsonError] = useState<string | null>(null);
  const store = useConfigStore();

  // Determine whether to use external state or Zustand store
  const isExternallyManaged = externalSetValue !== undefined;

  const currentValue = isExternallyManaged
    ? externalValue
    : store.configsByAgentId[agentId]?.[id];

  const handleValueChange = (newValue: any) => {
    setJsonError(null); // Clear JSON error on any change
    if (isExternallyManaged && externalSetValue) {
      externalSetValue(newValue);
    } else {
      store.updateConfig(agentId, id, newValue);
    }
  };

  const validateJson = (value: string): boolean => {
    try {
      JSON.parse(value);
      setJsonError(null);
      return true;
    } catch (error) {
      setJsonError((error as Error).message);
      return false;
    }
  };

  const handleJsonChange = (value: string) => {
    if (validateJson(value)) {
      try {
        const parsed = JSON.parse(value);
        handleValueChange(parsed);
      } catch {
        // If parsing fails, keep as string
        handleValueChange(value);
      }
    } else {
      // Still update the raw value for editing
      handleValueChange(value);
    }
  };

  return (
    <div className={cn("space-y-3", className)}>
      <div>
        <Label
          htmlFor={id}
          className="text-sm font-medium"
        >
          {label}
        </Label>
        {description && (
          <p className="text-muted-foreground mt-1 text-xs">{description}</p>
        )}
      </div>

      <div className="space-y-2">
        {type === "switch" && (
          <div className="flex items-center space-x-2">
            <Switch
              id={id}
              checked={currentValue || false}
              onCheckedChange={handleValueChange}
            />
            <Label
              htmlFor={id}
              className="text-sm"
            >
              {currentValue ? "Enabled" : "Disabled"}
            </Label>
          </div>
        )}

        {type === "text" && (
          <Input
            id={id}
            value={currentValue || ""}
            onChange={(e) => handleValueChange(e.target.value)}
            placeholder={placeholder}
          />
        )}

        {type === "textarea" && (
          <Textarea
            id={id}
            value={currentValue || ""}
            onChange={(e) => handleValueChange(e.target.value)}
            placeholder={placeholder}
          />
        )}

        {type === "number" && (
          <Input
            id={id}
            type="number"
            value={currentValue || ""}
            onChange={(e) => {
              const numValue = parseFloat(e.target.value);
              handleValueChange(isNaN(numValue) ? "" : numValue);
            }}
            placeholder={placeholder}
            min={min}
            max={max}
            step={step}
          />
        )}

        {type === "slider" && (
          <div className="space-y-4">
            <Slider
              value={[currentValue || min]}
              onValueChange={(value) => handleValueChange(value[0])}
              max={max}
              min={min}
              step={step}
              className="w-full"
            />
            <div className="text-muted-foreground flex justify-between text-xs">
              <span>Min: {min}</span>
              <span className="font-medium">
                Current: {currentValue || min}
              </span>
              <span>Max: {max}</span>
            </div>
          </div>
        )}

        {type === "select" && (
          <Select
            value={currentValue || ""}
            onValueChange={handleValueChange}
          >
            <SelectTrigger>
              <SelectValue placeholder={placeholder || "Select an option"} />
            </SelectTrigger>
            <SelectContent>
              {options?.map((option, index) => (
                <SelectItem
                  key={`${option.value}-${index}`}
                  value={option.value}
                >
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}

        {type === "json" && (
          <div className="space-y-2">
            <Textarea
              id={id}
              value={
                typeof currentValue === "string"
                  ? currentValue
                  : JSON.stringify(currentValue, null, 2)
              }
              onChange={(e) => handleJsonChange(e.target.value)}
              placeholder={placeholder || '{"key": "value"}'}
              rows={6}
              className="font-mono text-sm"
            />
            {jsonError && (
              <Alert variant="destructive">
                <AlertCircle className="h-4 w-4" />
                <AlertDescription>Invalid JSON: {jsonError}</AlertDescription>
              </Alert>
            )}
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={
                !currentValue || typeof currentValue !== "string" || !!jsonError
              }
              onClick={() => {
                if (typeof currentValue === "string") {
                  try {
                    const formatted = JSON.stringify(
                      JSON.parse(currentValue),
                      null,
                      2,
                    );
                    handleValueChange(formatted);
                  } catch (error) {
                    console.error("Failed to format JSON:", error);
                  }
                }
              }}
            >
              Format JSON
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

export type { ConfigFieldProps, Option };
