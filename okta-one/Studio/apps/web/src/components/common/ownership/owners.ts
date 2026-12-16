// Plain owner helpers shared by the Define ownership step and the add dialog.
// Kept free of UI code so the shared step does not pull in the Radix table.

export interface OwnershipUser {
  id: string;
  name: string;
  email: string;
  isCreator?: boolean;
}

export type OwnershipPayloadOwner = string;

export function toOwnershipPayload(
  owners: OwnershipUser[],
): OwnershipPayloadOwner[] {
  return dedupeOwners(owners).map((owner) => owner.email);
}

export function isPrimaryOwner(owner: OwnershipUser): boolean {
  return owner.isCreator === true;
}

export function dedupeOwners(owners: OwnershipUser[]): OwnershipUser[] {
  const byEmail = new Map<string, OwnershipUser>();
  for (const owner of owners) {
    const email = owner.email.toLowerCase();
    const existing = byEmail.get(email);
    if (!existing || isPrimaryOwner(owner)) {
      byEmail.set(email, owner);
    }
  }
  return Array.from(byEmail.values());
}

function idFromEmail(email: string): string {
  return email
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

function nameFromEmail(email: string): string {
  const localPart = email.trim().split("@")[0] ?? "";
  const [firstName = "", lastName = ""] = localPart.split(".");
  return [firstName, lastName]
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function ownerFromEmail(
  email: string,
  options: { isCreator?: boolean } = {},
): OwnershipUser {
  const normalizedEmail = email.trim().toLowerCase();
  return {
    id: idFromEmail(normalizedEmail),
    name: nameFromEmail(normalizedEmail) || normalizedEmail,
    email: normalizedEmail,
    ...(options.isCreator ? { isCreator: true } : {}),
  };
}

export function isOktaEmail(email: string): boolean {
  return /^[^\s@]+@okta\.com$/i.test(email.trim());
}
