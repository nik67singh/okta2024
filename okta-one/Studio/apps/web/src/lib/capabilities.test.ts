import {
  canManageReviewers,
  canEditSkillByScope,
  hasStudioRole,
  isReviewerOnly,
  parseRbacAccess,
} from "./capabilities";

const basePayload = {
  isSuperAdmin: false,
  email: "user@okta.com",
  ownership: {},
};

describe("canManageReviewers", () => {
  it("allows Super Admins and skill owners", () => {
    expect(
      canManageReviewers({
        ...basePayload,
        isSuperAdmin: true,
        ownership: {},
        policies: {},
      }),
    ).toBe(true);
    expect(
      canManageReviewers({
        ...basePayload,
        ownership: { skill: ["skill-1"] },
        policies: {},
      }),
    ).toBe(true);
  });

  it("denies users without skill ownership", () => {
    expect(
      canManageReviewers({
        ...basePayload,
        ownership: { skill: [] },
        policies: {},
      }),
    ).toBe(false);
    expect(canManageReviewers(null)).toBe(false);
  });
});

describe("parseRbacAccess effectiveRole (BTGAI-3773)", () => {
  it.each(["super_admin", "owner", "skill_sme", "any_user"] as const)(
    "accepts %s",
    (effectiveRole) => {
      expect(
        parseRbacAccess({ ...basePayload, effectiveRole }).effectiveRole,
      ).toBe(effectiveRole);
    },
  );

  it("tolerates an older backend that omits the field", () => {
    expect(parseRbacAccess(basePayload).effectiveRole).toBeUndefined();
  });

  it("rejects an unknown role rather than reading it as having one", () => {
    expect(() =>
      parseRbacAccess({ ...basePayload, effectiveRole: "admin" }),
    ).toThrow("Invalid RBAC effective role response");
  });
});

describe("hasStudioRole", () => {
  it("is false only for any_user", () => {
    expect(
      hasStudioRole(
        parseRbacAccess({ ...basePayload, effectiveRole: "any_user" }),
      ),
    ).toBe(false);
    for (const effectiveRole of ["super_admin", "owner", "skill_sme"]) {
      expect(
        hasStudioRole(parseRbacAccess({ ...basePayload, effectiveRole })),
      ).toBe(true);
    }
  });

  it("fails open when the field is missing, so a rollout cannot lock everyone out", () => {
    expect(hasStudioRole(parseRbacAccess(basePayload))).toBe(true);
  });
});

describe("isReviewerOnly", () => {
  it("opens the restricted reviewer chat for an assumed Skill SME", () => {
    expect(
      isReviewerOnly(
        parseRbacAccess({
          ...basePayload,
          effectiveRole: "skill_sme",
          assumption: {
            active: true,
            role: "skill_sme",
            expiresAt: "2026-09-26T17:00:00Z",
          },
        }),
      ),
    ).toBe(true);
  });

  it("keeps assumed Owner and any-user sessions out of reviewer chat", () => {
    for (const role of ["owner", "any_user"] as const) {
      expect(
        isReviewerOnly(
          parseRbacAccess({
            ...basePayload,
            effectiveRole: role,
            assumption: {
              active: true,
              role,
              expiresAt: "2026-09-26T17:00:00Z",
            },
          }),
        ),
      ).toBe(false);
    }
  });
});

describe("parseRbacAccess assumption (BTGAI-3729)", () => {
  const expiresAt = "2026-09-26T17:00:00Z";

  it.each(["owner", "skill_sme", "any_user"] as const)(
    "accepts an assumed %s role",
    (role) => {
      expect(
        parseRbacAccess({
          ...basePayload,
          assumption: { active: true, role, expiresAt },
        }).assumption?.role,
      ).toBe(role);
    },
  );

  it.each(["super_admin", "admin"])("rejects %s as an assumed role", (role) => {
    expect(() =>
      parseRbacAccess({
        ...basePayload,
        assumption: { active: true, role, expiresAt },
      }),
    ).toThrow("Invalid RBAC role assumption response");
  });
});

describe("canEditSkillByScope for an assumed owner (BTGAI-3729)", () => {
  const assumedOwner = parseRbacAccess({
    ...basePayload,
    isSuperAdmin: false,
    effectiveRole: "owner",
    assumption: {
      active: true,
      role: "owner",
      expiresAt: "2026-09-26T17:00:00Z",
    },
    ownership: { skill: ["skill-1"] },
    policies: {
      "skill:edit": { allowed: true, filterByOwner: true },
    },
  });

  it("allows editing only skills the real user owns", () => {
    expect(
      canEditSkillByScope(assumedOwner, {
        skill_id: "skill-1",
        skill_name: "owned",
      }),
    ).toBe(true);
    expect(
      canEditSkillByScope(assumedOwner, {
        skill_id: "skill-2",
        skill_name: "someone-elses",
      }),
    ).toBe(false);
  });

  it("stays scoped to owned skills even when the skill:edit policy is unfiltered", () => {
    const unfiltered = parseRbacAccess({
      ...basePayload,
      isSuperAdmin: false,
      effectiveRole: "owner",
      assumption: {
        active: true,
        role: "owner",
        expiresAt: "2026-09-26T17:00:00Z",
      },
      ownership: { skill: ["skill-1"] },
      policies: {
        "skill:edit": { allowed: true, filterByOwner: false },
      },
    });

    expect(
      canEditSkillByScope(unfiltered, {
        skill_id: "skill-1",
        skill_name: "owned",
      }),
    ).toBe(true);
    expect(
      canEditSkillByScope(unfiltered, {
        skill_id: "skill-2",
        skill_name: "someone-elses",
      }),
    ).toBe(false);
  });
});
