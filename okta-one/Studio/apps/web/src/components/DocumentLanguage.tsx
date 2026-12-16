"use client";

import { useEffect } from "react";

export function DocumentLanguage() {
  useEffect(() => {
    const language = navigator.languages?.[0] ?? navigator.language;
    if (language && /^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$/.test(language)) {
      document.documentElement.lang = language;
    }
  }, []);

  return null;
}
