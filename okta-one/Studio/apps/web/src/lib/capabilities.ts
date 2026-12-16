export const STUDIO_ENTITY_TYPES = [
  "skill",
  "tool",
  "document_collection",
  "udp_data_collection",
  "udp_data_source",
] as const;

export type StudioEntityType = (typeof STUDIO_ENTITY_TYPES)[number];

export type Ownership = Partial<Record<StudioEntityType, string[]>> &
  Record<string, string[] | undefined>;

// The exact (resource, action) pairs BTGAI-3248 wires require_policy()/get_policy() onto —
// mirrors rbac_routes.py's _POLICY_CHECKS. Unlike StudioEntityType above (an open-ended,
// growable key space), this list is meant to stay in lockstep with the backend's own
// _POLICY_KEYS; a key the backend adds later shows up as an extra, tolerated entry (see
// parseRbacAccess) until this list is updated to match.
export const STUDIO_POLICY_KEYS = [
  "skill:create",
  "skill:edit",
  "skill:read",
  "chat:use",
  "eval_run:run",
  "eval_run:read",
  "dataset:upload",
  "feedback:read",
  // Page-read policies (BTGAI-3773): only decide which Studio pages render.
  "dashboard:read",
  "tools:read",
  "data:read",
  "coworkers:read",
] as const;

export type PolicyKey = (typeof STUDIO_POLICY_KEYS)[number];

export interface PolicyCapability {
  allowed: boolean;
  filterByOwner: boolean;
  skillNames: string[];
}

// Every known key is always present (see rbac_routes.py's AccessResponse.policies docstring —
// a policy floor is a property of the deploy tier, not of what the caller owns), but the type
// stays Partial + open-ended, same convention as Ownership, so an unrecognised key from a
// newer backend build cannot fail a type check that assumes a closed set.
export type Policies = Partial<Record<PolicyKey, PolicyCapability>> &
  Record<string, PolicyCapability | undefined>;

// The three fixed roles a Super Admin can simulate via role assumption (BTGAI-3248,
// BTGAI-3729). Mirrors the backend's AssumedRole enum exactly — see rbac_routes.py's
// role-assumption endpoints. `super_admin` is deliberately absent: reverting is the way back
// to it. An assumed `owner` is not a Super Admin (isSuperAdmin=false) and keeps the real
// user's ownership map, so it can edit only what that user owns.
export const ASSUMABLE_ROLES = ["owner", "skill_sme", "any_user"] as const;

export type AssumedRole = (typeof ASSUMABLE_ROLES)[number];

// The caller's highest Studio role (BTGAI-3773). Mirrors rbac_routes.py's EffectiveRole.
// `any_user` is not a grant — it means signed in with no Studio role at all.
export const STUDIO_ROLES = [
  "super_admin",
  "owner",
  "skill_sme",
  "any_user",
] as const;

export type StudioRole = (typeof STUDIO_ROLES)[number];

export interface RbacAccessResponse {
  isSuperAdmin: boolean;
  isReviewer?: boolean;
  email: string;
  effectiveRole?: StudioRole;
  canAssumeRole?: boolean;
  assumption?: RoleAssumption | null;
  canSwitchReviewerView?: boolean;
  activeView?: "builder" | "reviewer";
  ownership: Ownership;
  policies: Policies;
}

export interface RoleAssumption {
  active: true;
  role: AssumedRole;
  expiresAt: string;
}

export interface CapabilityState {
  access: RbacAccessResponse | null;
  isLoading: boolean;
  error: string | null;
  refresh: (options?: { throwOnError?: boolean }) => Promise<void>;
  assumeRole?: (role: AssumedRole) => Promise<void>;
  revertRole?: () => Promise<void>;
  switchToReviewerView?: () => Promise<void>;
  switchToBuilderView?: () => Promise<void>;
  isSuperAdmin: boolean;
  isReviewerOnly?: boolean;
  owns: (entityType: StudioEntityType, entityId: string) => boolean;
  hasOwnership: (entityType: StudioEntityType) => boolean;
  canUsePolicy: (policyKey: PolicyKey) => boolean;
  hasStudioRole: boolean;
}

export function isSuperAdmin(access: RbacAccessResponse | null): boolean {
  return access?.isSuperAdmin ?? false;
}

export function isReviewerOnly(access: RbacAccessResponse | null): boolean {
  if (access?.activeView === "reviewer") return true;
  // Local role assumption lets a real Super Admin exercise the exact restricted SME
  // experience. The backend suppresses the actor's real grants while this assumption is
  // active; mirror that here instead of requiring a persisted reviewer grant.
  if (access?.assumption?.role === "skill_sme") return true;
  if (!access?.isReviewer || access.isSuperAdmin) return false;
  return (access.ownership.skill?.length ?? 0) === 0;
}

// Presentation only. A missing effectiveRole (an older backend mid-rollout) counts as having
// a role: this decides whether pages render at all, so guessing "no role" would lock every
// user out of the UI until the backend caught up — and the API still enforces either way.
// No access payload (still loading, or the request failed) is likewise not "no role"; callers
// handle loading/error themselves.
export function hasStudioRole(access: RbacAccessResponse | null): boolean {
  return access?.effectiveRole !== "any_user";
}

export function owns(
  access: RbacAccessResponse | null,
  entityType: StudioEntityType,
  entityId: string,
): boolean {
  return access?.ownership[entityType]?.includes(entityId) ?? false;
}

export function hasOwnership(
  access: RbacAccessResponse | null,
  entityType: StudioEntityType,
): boolean {
  return (access?.ownership[entityType]?.length ?? 0) > 0;
}

export function canManageReviewers(access: RbacAccessResponse | null): boolean {
  return isSuperAdmin(access) || hasOwnership(access, "skill");
}

// Presentation only — same caveat as `owns`/`hasOwnership`. `allowed` does not account for
// per-entity ownership (see PolicyCapability's docstring on the backend), so for
// skill/chat/eval_run/dataset a real write can still 403 for a non-owner even when this is
// true. Missing key (a newer PolicyKey this build doesn't list yet) defaults to false —
// fail closed, matching require_policy()'s own default for an unseeded row.
export function canUsePolicy(
  access: RbacAccessResponse | null,
  policyKey: PolicyKey,
): boolean {
  return access?.policies[policyKey]?.allowed ?? false;
}

// skill:edit's scoped role (skill_sme) grants edit access by skill name, not by the
// ownership map — mirrors the filterByOwner + skillNames pattern feedback-tab.tsx uses for
// feedback:read. When the policy has filterByOwner disabled, require_policy() (rbac.py) drops
// the per-entity check entirely, so `allowed` alone (from canUsePolicy) already means the
// backend permits editing ANY skill — only a filterByOwner=true policy needs the additional
// per-skill owns()/skillNames check. The exception is an assumed owner: it is scoped to the
// real user's own skills whatever the flag says.
export function canEditSkillByScope(
  access: RbacAccessResponse | null,
  skill: { skill_id: string; skill_name: string },
): boolean {
  if (!canUsePolicy(access, "skill:edit")) return false;
  if (isSuperAdmin(access)) return true;
  const policy = access?.policies["skill:edit"];
  // An assumed owner is always scoped to what the real user owns, even under an unfiltered
  // policy (the backend checks the route's target for it regardless of filterByOwner).
  if (!policy?.filterByOwner && access?.effectiveRole !== "owner") return true;
  return (
    owns(access, "skill", skill.skill_id) ||
    policy.skillNames.includes(skill.skill_name)
  );
}

export function parseRbacAccess(payload: unknown): RbacAccessResponse {
  if (!payload || typeof payload !== "object") {
    throw new Error("Invalid RBAC access response");
  }

  const candidate = payload as Record<string, unknown>;
  if (
    typeof candidate.isSuperAdmin !== "boolean" ||
    typeof candidate.email !== "string" ||
    !candidate.ownership ||
    typeof candidate.ownership !== "object" ||
    Array.isArray(candidate.ownership)
  ) {
    throw new Error("Invalid RBAC access response");
  }

  const ownership: Ownership = {};
  for (const [entityType, ids] of Object.entries(
    candidate.ownership as Record<string, unknown>,
  )) {
    if (!Array.isArray(ids) || !ids.every((id) => typeof id === "string")) {
      throw new Error("Invalid RBAC ownership response");
    }
    ownership[entityType] = ids;
  }

  let assumption: RoleAssumption | null = null;
  if (candidate.assumption !== undefined && candidate.assumption !== null) {
    if (typeof candidate.assumption !== "object") {
      throw new Error("Invalid RBAC role assumption response");
    }
    const value = candidate.assumption as Record<string, unknown>;
    if (
      value.active !== true ||
      typeof value.role !== "string" ||
      !ASSUMABLE_ROLES.includes(value.role as AssumedRole) ||
      typeof value.expiresAt !== "string"
    ) {
      throw new Error("Invalid RBAC role assumption response");
    }
    assumption = value as unknown as RoleAssumption;
  }

  // Optional for the same mid-rollout reason as `policies` below; an unknown value is still
  // rejected so a typo cannot silently read as "has a role".
  let effectiveRole: StudioRole | undefined;
  if (candidate.effectiveRole !== undefined) {
    if (!STUDIO_ROLES.includes(candidate.effectiveRole as StudioRole)) {
      throw new Error("Invalid RBAC effective role response");
    }
    effectiveRole = candidate.effectiveRole as StudioRole;
  }

  // Defaulted rather than required: an older backend build (mid-rollout) would omit this
  // field entirely, and canUsePolicy already defaults an absent key to false — so treating
  // the whole map as absent-but-valid is consistent with that per-key fallback, not a
  // separate special case.
  const policies: Policies = {};
  if (candidate.policies !== undefined) {
    if (
      typeof candidate.policies !== "object" ||
      Array.isArray(candidate.policies)
    ) {
      throw new Error("Invalid RBAC policies response");
    }
    for (const [policyKey, capability] of Object.entries(
      candidate.policies as Record<string, unknown>,
    )) {
      if (
        !capability ||
        typeof capability !== "object" ||
        typeof (capability as Record<string, unknown>).allowed !== "boolean" ||
        typeof (capability as Record<string, unknown>).filterByOwner !==
          "boolean"
      ) {
        throw new Error("Invalid RBAC policy capability entry");
      }
      const skillNames = (capability as Record<string, unknown>).skillNames;
      if (
        skillNames !== undefined &&
        (!Array.isArray(skillNames) ||
          !skillNames.every((name) => typeof name === "string"))
      ) {
        throw new Error("Invalid RBAC policy skill scope");
      }
      policies[policyKey] = {
        ...(capability as Omit<PolicyCapability, "skillNames">),
        skillNames: skillNames ?? [],
      };
    }
  }

  return {
    isSuperAdmin: candidate.isSuperAdmin,
    isReviewer: candidate.isReviewer === true,
    email: candidate.email,
    effectiveRole,
    canAssumeRole: candidate.canAssumeRole === true,
    assumption,
    canSwitchReviewerView:
      candidate.canSwitchReviewerView === true ||
      (candidate.isReviewer === true &&
        (candidate.isSuperAdmin === true ||
          (ownership.skill?.length ?? 0) > 0)),
    activeView: candidate.activeView === "reviewer" ? "reviewer" : "builder",
    ownership,
    policies,
  };
}
