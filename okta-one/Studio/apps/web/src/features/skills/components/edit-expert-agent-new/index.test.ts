import { draftFromSkill } from "./draft-adapter";
import type { SkillResponse } from "@/lib/apiClient";
import {
  canSaveEditDraft,
  getEditProfileErrors,
  hasRequiredUtterances,
} from "./validation";

describe("edit draft requirements", () => {
  const draft = {
    categoryId: "cat-1",
    description: "IT requests",
    skillName: "IT",
    systemInstruction: "Help employees",
    utterances: Array.from({ length: 10 }, (_, index) => `Question ${index}`),
    owners: [],
    selectedToolIds: [],
    selectedCollectionId: "",
  };

  it.each([0, 9, 10, 11])(
    "requires ten nonblank utterances (count %s)",
    (count) => {
      const data = {
        ...draft,
        utterances: Array.from(
          { length: count },
          (_, index) => `Question ${index}`,
        ),
      };
      expect(hasRequiredUtterances(data)).toBe(count >= 10);
      expect(canSaveEditDraft(data)).toBe(count >= 10);
    },
  );

  it("does not count whitespace as an utterance", () => {
    expect(
      canSaveEditDraft({
        ...draft,
        utterances: [...draft.utterances.slice(0, 9), "  ", ""],
      }),
    ).toBe(false);
  });

  it.each([
    "skillName",
    "description",
    "categoryId",
    "systemInstruction",
  ] as const)("requires %s", (field) => {
    const data = { ...draft, [field]: "  " };
    expect(getEditProfileErrors(data)[field]).toBeTruthy();
    expect(canSaveEditDraft(data)).toBe(false);
  });

  it("does not require optional tools or collections for saving", () => {
    expect(canSaveEditDraft(draft)).toBe(true);
    expect(getEditProfileErrors(draft)).toEqual({});
  });
});

describe("draftFromSkill", () => {
  it("maps an existing coworker skill into the new stepper draft shape", () => {
    const skill: SkillResponse = {
      category_id: "cat-1",
      category_name: "IT Support",
      collection_id: "collection-1",
      collection_name: "FAQ",
      collection_source: "UDP",
      created_at: "2026-09-10T00:00:00",
      created_by: "owner@okta.com",
      escalation_rule: null,
      guardrail_config: null,
      last_updated_by: "owner@okta.com",
      owners: [
        {
          display_name: "Owner User",
          email: "owner@okta.com",
          status: "active",
          user_id: "owner-id",
        },
      ],
      skill_description: "Routes IT requests",
      skill_id: "skill-1",
      skill_name: "IT support",
      status: "draft",
      system_prompt_name: "prompt-name",
      tools: [
        { injected_params: {}, tool_id: "tool-1", tool_name: "Ticketing" },
      ],
      updated_at: "2026-09-10T00:00:00",
      utterances: [
        {
          utterance_id: "utt-1",
          utterance_text: "Help me reset my password",
        },
      ],
    };

    expect(draftFromSkill(skill, "Be helpful.")).toEqual({
      categoryId: "cat-1",
      description: "Routes IT requests",
      owners: [
        {
          email: "owner@okta.com",
          id: "owner-okta-com",
          isCreator: true,
          name: "Owner",
        },
      ],
      selectedCollectionId: "collection-1",
      selectedToolIds: ["tool-1"],
      skillName: "IT support",
      systemInstruction: "Be helpful.",
      utterances: ["Help me reset my password"],
    });
  });
});
