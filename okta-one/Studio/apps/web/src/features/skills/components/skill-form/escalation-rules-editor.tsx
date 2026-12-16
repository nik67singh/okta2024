"use client";

import { useState, useEffect } from "react";
import { useFieldArray, Control, useWatch, Controller } from "react-hook-form";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  ChevronDown,
  ChevronUp,
  Plus,
  Trash2,
  X,
  Zap,
  MessageSquare,
} from "lucide-react";
import type { SkillFormValues } from "./types";
import type { EscalationRule } from "../../types";
import type { Tool } from "@/types/tool";
import { API_ENDPOINTS } from "@/lib/api-config";

interface Props {
  control: Control<SkillFormValues>;
  /** Set on the parent so the form's field array gets external pre-fills (AI convert) */
  onRulesChange?: (rules: EscalationRule[]) => void;
}

function TopicChipInput({
  value,
  onChange,
}: {
  value: string[];
  onChange: (chips: string[]) => void;
}) {
  const [inputText, setInputText] = useState("");

  const addChip = () => {
    const text = inputText.trim();
    if (!text || value.includes(text)) return;
    onChange([...value, text]);
    setInputText("");
  };

  return (
    <div className="space-y-1.5">
      {value.length > 0 && (
        <div className="flex flex-wrap gap-1.5 rounded-md border p-2">
          {value.map((chip) => (
            <Badge
              key={chip}
              variant="secondary"
              className="gap-1 pr-1 text-xs font-normal"
            >
              {chip}
              <button
                type="button"
                aria-label={`Remove ${chip}`}
                onClick={() => onChange(value.filter((c) => c !== chip))}
                className="hover:text-destructive rounded-full"
              >
                <X className="h-3 w-3" />
              </button>
            </Badge>
          ))}
        </div>
      )}
      <div className="flex gap-2">
        <Input
          placeholder="e.g., salary negotiations"
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addChip();
            }
          }}
          className="text-sm"
        />
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={addChip}
          disabled={!inputText.trim()}
          aria-label="Add topic"
        >
          <Plus className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}

function InjectedParamsEditor({
  value,
  onChange,
}: {
  value: Record<string, string>;
  onChange: (params: Record<string, string>) => void;
}) {
  const entries = Object.entries(value);
  const [newKey, setNewKey] = useState("");
  const [newVal, setNewVal] = useState("");

  const addParam = () => {
    const k = newKey.trim();
    const v = newVal.trim();
    if (!k) return;
    onChange({ ...value, [k]: v });
    setNewKey("");
    setNewVal("");
  };

  const removeParam = (key: string) => {
    const next = { ...value };
    delete next[key];
    onChange(next);
  };

  const updateParam = (key: string, val: string) => {
    onChange({ ...value, [key]: val });
  };

  return (
    <div className="space-y-2">
      {entries.map(([k, v]) => (
        <div
          key={k}
          className="flex items-center gap-2"
        >
          <Input
            value={k}
            readOnly
            className="bg-muted w-1/3 font-mono text-xs"
          />
          <Input
            value={v}
            onChange={(e) => updateParam(k, e.target.value)}
            className="flex-1 text-xs"
          />
          <Button
            type="button"
            variant="ghost"
            size="icon"
            onClick={() => removeParam(k)}
            aria-label={`Remove param ${k}`}
          >
            <X className="h-3.5 w-3.5" />
          </Button>
        </div>
      ))}
      <div className="flex items-center gap-2">
        <Input
          placeholder="key"
          value={newKey}
          onChange={(e) => setNewKey(e.target.value)}
          className="w-1/3 font-mono text-xs"
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addParam();
            }
          }}
        />
        <Input
          placeholder="value"
          value={newVal}
          onChange={(e) => setNewVal(e.target.value)}
          className="flex-1 text-xs"
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addParam();
            }
          }}
        />
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={addParam}
          disabled={!newKey.trim()}
          aria-label="Add param"
        >
          <Plus className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}

export function EscalationRulesEditor({ control, onRulesChange }: Props) {
  const { fields, append, remove } = useFieldArray({
    control,
    name: "escalation_rules",
  });

  const watchedRules = useWatch({ control, name: "escalation_rules" });

  const [expandedIndex, setExpandedIndex] = useState<number | null>(null);
  const [tools, setTools] = useState<Tool[]>([]);

  useEffect(() => {
    fetch(API_ENDPOINTS.tools)
      .then((r) => (r.ok ? r.json() : []))
      .then((data) => setTools(Array.isArray(data) ? data : []))
      .catch(() => {});
  }, []);

  // Notify parent of external pre-fills (e.g., AI convert result)
  useEffect(() => {
    if (onRulesChange && watchedRules) {
      onRulesChange(watchedRules as EscalationRule[]);
    }
  }, [watchedRules, onRulesChange]);

  const handleAddRule = () => {
    const newIndex = fields.length;
    append({
      name: "",
      type: "escalation_message",
      topics: [],
      message: "",
      tool_id: "",
      injected_params: {},
    });
    setExpandedIndex(newIndex);
  };

  if (fields.length === 0) {
    return (
      <div className="space-y-3">
        <div className="text-muted-foreground rounded-md border border-dashed p-4 text-center text-sm">
          No escalation rules defined. Add a rule to specify when and how to
          escalate conversations.
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={handleAddRule}
          className="gap-1.5"
        >
          <Plus className="h-3.5 w-3.5" />
          Add Escalation Rule
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {fields.map((field, index) => {
        const rule = (watchedRules?.[index] ?? field) as EscalationRule;
        const isExpanded = expandedIndex === index;
        const isMessage = rule.type === "escalation_message";

        return (
          <div
            key={field.id}
            className="bg-card rounded-md border"
          >
            {/* Rule header row */}
            <div className="flex items-center gap-2 px-3 py-2">
              <div className="flex-shrink-0">
                {isMessage ? (
                  <MessageSquare className="h-4 w-4 text-amber-600" />
                ) : (
                  <Zap className="h-4 w-4 text-blue-600" />
                )}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">
                  {rule.name || (
                    <span className="text-muted-foreground italic">
                      Untitled rule
                    </span>
                  )}
                </p>
                <p className="text-muted-foreground text-xs">
                  {isMessage ? "Send message" : "Trigger tool"} ·{" "}
                  {rule.topics?.length ?? 0} topic
                  {(rule.topics?.length ?? 0) !== 1 ? "s" : ""}
                </p>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="text-destructive hover:text-destructive h-7 w-7 flex-shrink-0"
                onClick={() => {
                  remove(index);
                  if (expandedIndex === index) setExpandedIndex(null);
                  else if (expandedIndex !== null && expandedIndex > index)
                    setExpandedIndex(expandedIndex - 1);
                }}
                aria-label="Delete rule"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="h-7 w-7 flex-shrink-0"
                onClick={() => setExpandedIndex(isExpanded ? null : index)}
                aria-label={isExpanded ? "Collapse rule" : "Expand rule"}
              >
                {isExpanded ? (
                  <ChevronUp className="h-4 w-4" />
                ) : (
                  <ChevronDown className="h-4 w-4" />
                )}
              </Button>
            </div>

            {/* Expanded editor */}
            {isExpanded && (
              <div className="space-y-4 border-t px-3 pt-3 pb-3">
                {/* Name */}
                <div className="space-y-1">
                  <Label className="text-xs">
                    Rule Name{" "}
                    <span className="text-muted-foreground font-normal">
                      (snake_case identifier)
                    </span>
                  </Label>
                  <Controller
                    control={control}
                    name={`escalation_rules.${index}.name`}
                    render={({ field }) => (
                      <Input
                        {...field}
                        placeholder="e.g., salary_negotiations"
                        className="font-mono text-sm"
                      />
                    )}
                  />
                </div>

                {/* Type */}
                <div className="space-y-1">
                  <Label className="text-xs">Action Type</Label>
                  <Controller
                    control={control}
                    name={`escalation_rules.${index}.type`}
                    render={({ field }) => (
                      <Select
                        value={field.value}
                        onValueChange={field.onChange}
                      >
                        <SelectTrigger className="text-sm">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="escalation_message">
                            <span className="flex items-center gap-2">
                              <MessageSquare className="h-3.5 w-3.5 text-amber-600" />
                              Send a Message
                            </span>
                          </SelectItem>
                          <SelectItem value="escalation_tool">
                            <span className="flex items-center gap-2">
                              <Zap className="h-3.5 w-3.5 text-blue-600" />
                              Trigger a Tool
                            </span>
                          </SelectItem>
                        </SelectContent>
                      </Select>
                    )}
                  />
                </div>

                {/* Topics */}
                <div className="space-y-1">
                  <Label className="text-xs">
                    Trigger Topics
                    <span className="text-muted-foreground ml-1 font-normal">
                      — press Enter or + to add
                    </span>
                  </Label>
                  <Controller
                    control={control}
                    name={`escalation_rules.${index}.topics`}
                    render={({ field }) => (
                      <TopicChipInput
                        value={field.value ?? []}
                        onChange={field.onChange}
                      />
                    )}
                  />
                </div>

                {/* Conditional: message or tool */}
                {isMessage ? (
                  <div className="space-y-1">
                    <Label className="text-xs">Response Message</Label>
                    <Controller
                      control={control}
                      name={`escalation_rules.${index}.message`}
                      render={({ field }) => (
                        <Textarea
                          {...field}
                          value={field.value ?? ""}
                          rows={3}
                          placeholder="e.g., Please reach out to your HR Business Partner directly."
                          className="text-sm"
                        />
                      )}
                    />
                  </div>
                ) : (
                  <>
                    <div className="space-y-1">
                      <Label className="text-xs">Tool</Label>
                      <Controller
                        control={control}
                        name={`escalation_rules.${index}.tool_id`}
                        render={({ field }) => (
                          <Select
                            value={field.value ?? ""}
                            onValueChange={field.onChange}
                          >
                            <SelectTrigger className="text-sm">
                              <SelectValue placeholder="Select a tool..." />
                            </SelectTrigger>
                            <SelectContent>
                              {tools.length === 0 ? (
                                <SelectItem
                                  value="__none__"
                                  disabled
                                >
                                  No tools registered
                                </SelectItem>
                              ) : (
                                tools.map((t) => {
                                  const fnName = t.toolNames?.[0];
                                  const label = fnName
                                    ? `${t.name} › ${fnName}`
                                    : t.name;
                                  return (
                                    <SelectItem
                                      key={t.id}
                                      value={t.id}
                                    >
                                      {label}
                                    </SelectItem>
                                  );
                                })
                              )}
                            </SelectContent>
                          </Select>
                        )}
                      />
                    </div>

                    <div className="space-y-1">
                      <Label className="text-xs">
                        Injected Parameters
                        <span className="text-muted-foreground ml-1 font-normal">
                          — key/value pairs passed to the tool
                        </span>
                      </Label>
                      <Controller
                        control={control}
                        name={`escalation_rules.${index}.injected_params`}
                        render={({ field }) => (
                          <InjectedParamsEditor
                            value={field.value ?? {}}
                            onChange={field.onChange}
                          />
                        )}
                      />
                    </div>
                  </>
                )}
              </div>
            )}
          </div>
        );
      })}

      <Button
        type="button"
        variant="outline"
        size="sm"
        onClick={handleAddRule}
        className="gap-1.5"
      >
        <Plus className="h-3.5 w-3.5" />
        Add Escalation Rule
      </Button>
    </div>
  );
}
