import type { SkillResponse } from "@/lib/apiClient";
import {
  canDeactivate,
  canMakeActive,
  canMakeDraft,
  canMarkFailed,
  canMoveToStaging,
  canSubmitForReview,
  canReactivate,
  replacedParent,
  statusOf,
} from "./lifecycle-rules";

// `status` is widened to string so tests can send what an older or newer backend might.
const skill = (
  overrides: Omit<Partial<SkillResponse>, "status"> & {
    status?: string | null;
  } = {},
): SkillResponse =>
  ({
    created_at: "2026-01-01T00:00:00Z",
    skill_description: "description",
    skill_id: "id",
    skill_name: "name",
    status: "draft",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  }) as SkillResponse;

describe("lifecycle rules", () => {
  it("reads a missing or padded status the way the rest of Studio does", () => {
    expect(statusOf(skill({ status: undefined }))).toBe("draft");
    expect(statusOf(skill({ status: " Active " }))).toBe("active");
  });

  it.each(["active", "draft", "pending", "staging", "failed"])(
    "offers Deactivate for a %s agent",
    (status) => {
      expect(canDeactivate(skill({ status }))).toBe(true);
      expect(canReactivate(skill({ status }))).toBe(false);
    },
  );

  it("offers only Reactivate for a deactivated agent", () => {
    const retired = skill({ status: "deactivated" });

    expect(canDeactivate(retired)).toBe(false);
    expect(canReactivate(retired)).toBe(true);
    expect(canMakeActive(retired)).toBe(false);
    expect(canMakeDraft(retired)).toBe(false);
  });

  describe("make active", () => {
    it.each(["draft", "pending", " Draft "])(
      "is offered for a %s agent",
      (status) => {
        expect(canMakeActive(skill({ status }))).toBe(true);
      },
    );

    it.each(["active", "staging", "deactivated", "failed"])(
      "is not offered for a %s agent",
      (status) => {
        expect(canMakeActive(skill({ status }))).toBe(false);
      },
    );
  });

  describe("make draft", () => {
    it.each(["active", "pending", "staging"])(
      "is offered for a %s agent",
      (status) => {
        expect(canMakeDraft(skill({ status }))).toBe(true);
      },
    );

    it.each(["draft", "deactivated", "failed"])(
      "is not offered for a %s agent",
      (status) => {
        expect(canMakeDraft(skill({ status }))).toBe(false);
      },
    );
  });

  describe("move to staging, submit for review and mark failed", () => {
    it("offers each only from its source status", () => {
      expect(canMoveToStaging(skill({ status: "draft" }))).toBe(true);
      expect(canMoveToStaging(skill({ status: "staging" }))).toBe(false);
      expect(canSubmitForReview(skill({ status: "staging" }))).toBe(true);
      expect(canSubmitForReview(skill({ status: "pending" }))).toBe(false);
      expect(canMarkFailed(skill({ status: "pending" }))).toBe(true);
      expect(canMarkFailed(skill({ status: "failed" }))).toBe(false);
      expect(canMarkFailed(skill({ status: "active" }))).toBe(false);
    });
  });

  it.each(["ready", "approved", "archived", "bogus"])(
    "offers no lifecycle move for an unrecognized %p status",
    (status) => {
      expect(canMakeActive(skill({ status }))).toBe(false);
      expect(canMakeDraft(skill({ status }))).toBe(false);
      expect(canMoveToStaging(skill({ status }))).toBe(false);
      expect(canSubmitForReview(skill({ status }))).toBe(false);
      expect(canMarkFailed(skill({ status }))).toBe(false);
    },
  );

  describe("the parent that making an agent active would replace", () => {
    const parent = skill({ skill_id: "parent", status: "active" });
    const clone = skill({
      skill_id: "clone",
      source_skill_id: "parent",
      status: "draft",
    });

    it("is the parent when it is still active", () => {
      expect(replacedParent(clone, [parent, clone])).toBe(parent);
    });

    it("is none for an agent that has no parent", () => {
      const plain = skill({ skill_id: "plain" });

      expect(replacedParent(plain, [parent, plain])).toBeUndefined();
    });

    it.each(["draft", "deactivated", "pending"])(
      "is none when the parent is %s",
      (status) => {
        const other = skill({ skill_id: "parent", status });

        expect(replacedParent(clone, [other, clone])).toBeUndefined();
      },
    );

    it("is none when the parent is not in the list", () => {
      expect(replacedParent(clone, [clone])).toBeUndefined();
    });
  });
});
