"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function isValidEmail(value: string): boolean {
  return EMAIL_PATTERN.test(value.trim());
}

export interface EmailPillsInputProps {
  value: string[];
  onChange: (next: string[]) => void;
  id?: string;
  placeholder?: string;
  helpText?: string;
  disabled?: boolean;
}

export function EmailPillsInput({
  value,
  onChange,
  id,
  placeholder = "team@okta.com",
  helpText = "Press Enter or click Add to include each email.",
  disabled = false,
}: EmailPillsInputProps) {
  const [draft, setDraft] = useState("");
  // Emails are case-insensitive for ownership; normalize before dedup + storage
  // so "Team@okta.com" and "team@okta.com" don't both end up on the list.
  const normalized = draft.trim().toLowerCase();
  const inputIsValid = normalized === "" || isValidEmail(normalized);
  const isDuplicate =
    normalized !== "" &&
    value.some((existing) => existing.toLowerCase() === normalized);
  const canAdd = !!normalized && inputIsValid && !isDuplicate && !disabled;

  function add() {
    if (!canAdd) return;
    onChange([...value, normalized]);
    setDraft("");
  }

  function remove(email: string) {
    onChange(value.filter((e) => e !== email));
  }

  return (
    <div className="space-y-1.5">
      <div className="flex gap-2">
        <Input
          id={id}
          type="email"
          placeholder={placeholder}
          value={draft}
          disabled={disabled}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
          aria-invalid={!inputIsValid || isDuplicate}
        />
        <Button
          type="button"
          onClick={add}
          disabled={!canAdd}
          className="shrink-0 bg-[var(--ods-blue-500)] text-white hover:bg-[var(--ods-blue-700)] disabled:opacity-50"
        >
          Add
        </Button>
      </div>
      {value.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {value.map((email) => (
            <span
              key={email}
              className="inline-flex items-center gap-1.5 rounded-full bg-blue-100 px-3 py-1 text-xs font-medium text-blue-700"
            >
              {email}
              {!disabled && (
                <button
                  type="button"
                  onClick={() => remove(email)}
                  aria-label={`Remove ${email}`}
                  className="hover:text-blue-900"
                >
                  <X
                    aria-hidden="true"
                    className="h-3 w-3"
                  />
                </button>
              )}
            </span>
          ))}
        </div>
      )}
      {!inputIsValid ? (
        <p className="text-xs text-red-600">
          Enter a valid email address (e.g. team@okta.com).
        </p>
      ) : isDuplicate ? (
        <p className="text-xs text-red-600">
          {normalized} is already in the list.
        </p>
      ) : (
        <p className="text-muted-foreground text-xs">{helpText}</p>
      )}
    </div>
  );
}
