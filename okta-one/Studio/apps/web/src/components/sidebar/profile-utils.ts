export function getInitials(displayName: string) {
  const words = displayName
    .replace(/@.*/, "")
    .split(/[.\s_-]+/)
    .filter(Boolean);

  return `${words[0][0]}${words[1]?.[0] || ""}`.toUpperCase();
}
