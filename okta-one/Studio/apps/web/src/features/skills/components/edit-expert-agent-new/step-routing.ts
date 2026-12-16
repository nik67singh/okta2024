const stepQueryValues: Record<string, string> = {
  profile: "profile",
  utterances: "set-utterances",
  "mcp-tools": "mcp-tools",
  "data-collections": "data-collections",
  ownership: "add-user",
  review: "review",
};

export function getEditStepId(value: string | null): string {
  if (value === "set-uttraces") return "utterances";
  return (
    Object.entries(stepQueryValues).find(
      ([id, query]) => value === id || value === query,
    )?.[0] ?? "profile"
  );
}

export function getEditStepUrl(href: string, stepId: string): string {
  const url = new URL(href);
  url.searchParams.set("step", stepQueryValues[stepId] ?? "profile");
  return `${url.pathname}${url.search}${url.hash}`;
}
