import type { Skill } from "../../types";
import { ownerFromCreatedBy, ownersFromSkill } from "./ownership-prefill";

function buildSkill(overrides: Partial<Skill> = {}): Skill {
  return {
    skill_id: "skill-1",
    skill_name: "Test skill",
    skill_description: "desc",
    is_enabled: true,
    status: "draft",
    priority: 1,
    system_prompt_name: null,
    guardrail_config: null,
    escalation_rule: null,
    is_deleted: false,
    created_at: "2026-01-01T00:00:00.000Z",
    updated_at: "2026-01-01T00:00:00.000Z",
    category_id: null,
    category_name: null,
    collection_id: null,
    collection_source: null,
    collection_name: null,
    created_by: null,
    last_updated_by: null,
    tools: [],
    utterances: [],
    owners: [],
    ...overrides,
  };
}

describe("skill-form ownership prefill", () => {
  it("includes created_by as primary owner when skill owners are provided", () => {
    const skill = buildSkill({
      created_by: "creator.user@okta.com",
      owners: [
        { user_id: "u1", email: "Owner.One@Okta.com" },
        { user_id: "u2", email: "owner.two@okta.com" },
      ],
    });

    const result = ownersFromSkill(skill);

    expect(result).toEqual([
      expect.objectContaining({
        email: "creator.user@okta.com",
        isCreator: true,
      }),
      expect.objectContaining({
        email: "owner.one@okta.com",
      }),
      expect.objectContaining({
        email: "owner.two@okta.com",
      }),
    ]);

    expect(result[1]).not.toHaveProperty("isCreator");
    expect(result[2]).not.toHaveProperty("isCreator");
  });

  it("does not duplicate created_by when already present in owners", () => {
    const skill = buildSkill({
      created_by: "creator.user@okta.com",
      owners: [
        { user_id: "u1", email: "creator.user@okta.com" },
        { user_id: "u2", email: "owner.two@okta.com" },
      ],
    });

    const result = ownersFromSkill(skill);

    expect(result).toEqual([
      expect.objectContaining({
        email: "creator.user@okta.com",
        isCreator: true,
      }),
      expect.objectContaining({
        email: "owner.two@okta.com",
      }),
    ]);
  });

  it("falls back to created_by when owners are empty", () => {
    const skill = buildSkill({
      created_by: "creator.user@okta.com",
      owners: [],
    });

    const result = ownersFromSkill(skill);

    expect(result).toEqual([
      expect.objectContaining({
        email: "creator.user@okta.com",
        isCreator: true,
      }),
    ]);
  });

  it("returns empty when both owners and created_by are missing", () => {
    const skill = buildSkill({
      created_by: null,
      owners: [],
    });

    expect(ownersFromSkill(skill)).toEqual([]);
    expect(ownerFromCreatedBy(null)).toEqual([]);
  });

  it("filters out legacy non-email created_by values like 'system'", () => {
    expect(ownerFromCreatedBy("system")).toEqual([]);

    const skill = buildSkill({
      created_by: "system",
      owners: [{ user_id: "u1", email: "owner.two@okta.com" }],
    });

    expect(ownersFromSkill(skill)).toEqual([
      expect.objectContaining({ email: "owner.two@okta.com" }),
    ]);
  });

  it("filters out non-Okta email created_by values", () => {
    expect(ownerFromCreatedBy("someone@example.com")).toEqual([]);
  });
});
