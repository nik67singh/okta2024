"use client";

import React, { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface LegacyAgentModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onConnect: (deploymentUrl: string, agentId: string) => void;
}

export function LegacyAgentModal({
  open,
  onOpenChange,
  onConnect,
}: LegacyAgentModalProps) {
  const [deploymentUrl, setDeploymentUrl] = useState("");
  const [agentId, setAgentId] = useState("");
  const [error, setError] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError("");

    if (!deploymentUrl.trim()) {
      setError("Deployment URL is required.");
      return;
    }

    try {
      new URL(deploymentUrl.trim());
    } catch {
      setError("Please enter a valid URL.");
      return;
    }

    if (!agentId.trim()) {
      setError("Agent ID is required.");
      return;
    }

    onConnect(deploymentUrl.trim(), agentId.trim());
    onOpenChange(false);
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Connect to Legacy Agent</DialogTitle>
          <DialogDescription>
            Enter the deployment URL and agent ID for the legacy agent you want
            to chat with.
          </DialogDescription>
        </DialogHeader>
        <form
          onSubmit={handleSubmit}
          className="space-y-4"
        >
          <div className="space-y-2">
            <Label htmlFor="deployment-url">Deployment URL</Label>
            <Input
              id="deployment-url"
              placeholder="https://your-deployment.example.com"
              value={deploymentUrl}
              onChange={(e) => setDeploymentUrl(e.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="agent-id">Agent ID</Label>
            <Input
              id="agent-id"
              placeholder="e.g. react_agent or a UUID"
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
            />
          </div>
          {error && (
            <p className="text-sm text-[var(--ods-red-500)]">{error}</p>
          )}
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
            >
              Cancel
            </Button>
            <Button type="submit">Connect</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
