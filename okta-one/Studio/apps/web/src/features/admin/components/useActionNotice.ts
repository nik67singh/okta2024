"use client";

import { useCallback, useState } from "react";

export type ActionNotice = { severity: "success" | "error"; text: string };

/** The latest outcome of a console action, shown in a banner above the tabs. */
export function useActionNotice() {
  const [notice, setNotice] = useState<ActionNotice>();
  const clearNotice = useCallback(() => setNotice(undefined), []);
  return { clearNotice, notice, setNotice };
}
