// An owner is either a user object with a display name (agents) or a plain email
// string (data sources and collections). Both reduce to the same summary below.
// Agents carry `display_name` (skill owners) or `name` (collision owners); data
// sources and collections carry plain emails. All three resolve to a name here.
export type OwnerLike =
  | {
      display_name?: string | null;
      name?: string | null;
      email?: string | null;
    }
  | string;

export type OwnerSummary = {
  ownerCount: number;
  ownerName: string;
  ownerNames: string[];
};

function formatEmailName(
  email: string | null | undefined,
  unknownLabel: string,
) {
  if (!email) return unknownLabel;

  return email
    .split("@")[0]
    .split(/[._-]/)
    .filter(Boolean)
    .map((part) => `${part.charAt(0).toUpperCase()}${part.slice(1)}`)
    .join(" ");
}

function getOwnerName(owner: OwnerLike, unknownLabel: string) {
  if (typeof owner === "string") return formatEmailName(owner, unknownLabel);

  const displayName = (owner.display_name ?? owner.name)?.trim();
  return displayName || formatEmailName(owner.email, unknownLabel);
}

// `createdBy` is the fallback owner when a record has none. The caller supplies
// the unknown label so this helper carries no feature copy.
export function getOwnerSummary({
  owners,
  createdBy,
  unknownLabel,
}: {
  owners: readonly OwnerLike[] | undefined;
  createdBy: string | null | undefined;
  unknownLabel: string;
}): OwnerSummary {
  const ownerList = owners ?? [];
  if (ownerList.length === 0) {
    const fallbackName = formatEmailName(createdBy, unknownLabel);
    return {
      ownerCount: 0,
      ownerName: fallbackName,
      ownerNames: [fallbackName],
    };
  }

  const ownerNames = ownerList.map((owner) =>
    getOwnerName(owner, unknownLabel),
  );
  return {
    ownerCount: ownerList.length,
    ownerName: ownerNames[0],
    ownerNames,
  };
}

export function getOwnersText(ownerNames: string[]) {
  return ownerNames.join(", ");
}
