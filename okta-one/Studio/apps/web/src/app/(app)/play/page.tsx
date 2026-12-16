"use client";

import { Suspense } from "react";
import { PlayPageShell } from "@/features/eval-new/play/PlayPageShell";

export default function PlayPage() {
  return (
    <Suspense>
      <PlayPageShell />
    </Suspense>
  );
}
