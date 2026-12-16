"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Loader2, Upload, X } from "lucide-react";
import type { GeneratedSkill, GeneratedTool } from "../../types";

interface Props {
  onNext: (skills: GeneratedSkill[], tools: GeneratedTool[]) => void;
  onCancel: () => void;
}

export function Step1Input({ onNext, onCancel }: Props) {
  const [text, setText] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingMessage, setLoadingMessage] = useState("");
  const [error, setError] = useState<string | null>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file?.type === "application/pdf") {
      setPdfFile(file);
      setText("");
    } else if (file) {
      setError("Only PDF files are supported.");
    }
  };

  const handleGenerate = async () => {
    if (!text.trim() && !pdfFile) {
      setError("Please enter requirements text or upload a PDF.");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      let requirementsText = text;

      if (pdfFile) {
        setLoadingMessage("Extracting text from PDF...");
        const base64 = await fileToBase64(pdfFile);
        const extractRes = await fetch(
          "/api/fastapi/expert-agents/extract-pdf",
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ pdf_base64: base64 }),
          },
        );
        if (!extractRes.ok)
          throw new Error("Failed to read PDF. Try pasting the text instead.");
        const extracted = await extractRes.json();
        requirementsText = extracted.text;
      }

      setLoadingMessage(
        "Analyzing requirements with AI (this takes 10–30 seconds)...",
      );
      const res = await fetch("/api/fastapi/expert-agents/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ requirements_text: requirementsText }),
      });

      if (!res.ok) throw new Error("Generation failed. Please try again.");

      const data = await res.json();

      if (!data.skills || data.skills.length === 0) {
        throw new Error(
          "AI could not identify any skills. Try providing more detail.",
        );
      }

      onNext(data.skills, data.tools ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "An error occurred.");
    } finally {
      setLoading(false);
      setLoadingMessage("");
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      {/* PDF Upload Zone */}
      <div>
        <Label className="text-sm font-medium">
          Option A — Upload a Requirements Document
        </Label>
        <div
          className="hover:border-primary mt-2 cursor-pointer rounded-lg border-2 border-dashed p-8 text-center transition-colors"
          onClick={() => document.getElementById("pdf-upload")?.click()}
        >
          {pdfFile ? (
            <div className="flex items-center justify-center gap-3">
              <span className="text-sm font-medium">{pdfFile.name}</span>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setPdfFile(null);
                }}
                className="text-muted-foreground hover:text-foreground"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <>
              <Upload className="text-muted-foreground mx-auto mb-2 h-8 w-8" />
              <p className="text-muted-foreground text-sm">
                Click to upload a PDF
              </p>
              <p className="text-muted-foreground mt-1 text-xs">
                Functional requirements, design docs, etc.
              </p>
            </>
          )}
          <input
            id="pdf-upload"
            type="file"
            accept=".pdf"
            className="hidden"
            onChange={handleFileChange}
          />
        </div>
      </div>

      {/* Divider */}
      <div className="flex items-center gap-4">
        <div className="flex-1 border-t" />
        <span className="text-muted-foreground text-sm font-medium">OR</span>
        <div className="flex-1 border-t" />
      </div>

      {/* Free-form text */}
      <div>
        <Label htmlFor="requirements-text">
          Option B — Describe Requirements as Text
        </Label>
        <Textarea
          id="requirements-text"
          rows={10}
          placeholder={`Describe what your AI agent needs to handle. Be specific. Example:

Our HR chatbot needs to handle:
1. Questions about leave policy — sick days, PTO, FMLA
2. Submitting time-off requests via Workday
3. Checking payslip and salary details
4. IT helpdesk tickets via ServiceNow

Compliance: must never discuss compensation benchmarks. Must escalate any
complaints to HR within 24 hours. PII must be masked in all responses.`}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setPdfFile(null);
          }}
          className="mt-2 text-sm"
          disabled={loading}
        />
      </div>

      {/* Loading message */}
      {loading && (
        <div className="text-muted-foreground bg-muted flex items-center gap-3 rounded-md p-3 text-sm">
          <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
          <span>{loadingMessage}</span>
        </div>
      )}

      {/* Error */}
      {error && <p className="text-destructive text-sm">{error}</p>}

      {/* Actions */}
      <div className="flex justify-between pt-2">
        <Button
          variant="outline"
          onClick={onCancel}
          disabled={loading}
        >
          Cancel
        </Button>
        <Button
          onClick={handleGenerate}
          disabled={loading || (!text.trim() && !pdfFile)}
        >
          {loading ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Generating...
            </>
          ) : (
            "Generate coworker skills →"
          )}
        </Button>
      </div>
    </div>
  );
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      resolve(result.split(",")[1]);
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}
