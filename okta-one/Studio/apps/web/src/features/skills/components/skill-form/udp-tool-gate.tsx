"use client";

import { useCallback, useState } from "react";
import { toast } from "@/components/ui/toast";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { CollectionSource } from "@/features/collections/unified-collection";
import { isUdpRagTool, type AvailableTool } from "./types";

interface PendingPrompt {
  udpTool: AvailableTool;
  onConfirm: () => void | Promise<void>;
}

/**
 * Pre-save guard: a skill bound to a UDP collection must include the UDP RAG
 * MCP tool, otherwise the runtime can't retrieve from the collection. Both
 * the create and edit forms call this — the gate either lets the save
 * through or surfaces a confirm dialog that adds the tool and proceeds.
 */
export function useUdpToolGate(tools: AvailableTool[]) {
  const [pending, setPending] = useState<PendingPrompt | null>(null);

  const check = useCallback(
    (
      collectionSource: string,
      selectedToolIds: Iterable<string>,
      proceed: (extraToolId?: string) => void | Promise<void>,
    ): boolean => {
      if (collectionSource !== CollectionSource.UDP) return true;
      const ids = [...selectedToolIds];
      const hasUdpTool = ids.some((id) => {
        const t = tools.find((tool) => tool.id === id);
        return t ? isUdpRagTool(t) : false;
      });
      if (hasUdpTool) return true;
      const udpTool = tools.find(isUdpRagTool);
      if (!udpTool) {
        toast.error(
          "UDP collection requires the UDP RAG MCP tool, but it isn't available in the tools list.",
          { richColors: true },
        );
        return false;
      }
      setPending({ udpTool, onConfirm: () => proceed(udpTool.id) });
      return false;
    },
    [tools],
  );

  const dialog = (
    <AlertDialog
      open={!!pending}
      onOpenChange={(o) => {
        if (!o) setPending(null);
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>UDP RAG MCP tool required</AlertDialogTitle>
          <AlertDialogDescription>
            You picked a UDP collection but the{" "}
            <span className="font-medium">
              {pending?.udpTool.name ?? "UDP RAG MCP"}
            </span>{" "}
            tool isn&apos;t selected. Without it, the agent can&apos;t retrieve
            from this collection. Add the tool and save?
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction
            onClick={async () => {
              const p = pending;
              setPending(null);
              if (p) await p.onConfirm();
            }}
          >
            Add tool &amp; save
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );

  return { check, dialog };
}
