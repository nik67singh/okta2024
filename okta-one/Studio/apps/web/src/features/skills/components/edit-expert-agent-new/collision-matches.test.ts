import type { UtteranceCollisionMatch } from "@/lib/apiClient";
import {
  getRowSeverity,
  normalizeCollisionMatches,
  severityForSimilarity,
} from "./collision-matches";

const match: UtteranceCollisionMatch = {
  utterance_text: "Reset password",
  matched_skill_id: "agent-1",
  matched_skill_name: "IT agent",
  matched_utterance_text: "Help with my password",
  similarity: 0.75,
};

describe("severityForSimilarity", () => {
  it("classifies scores strictly above 70% as high", () => {
    expect(severityForSimilarity(0.7001)).toBe("high");
    expect(severityForSimilarity(0.75)).toBe("high");
    expect(severityForSimilarity(0.85)).toBe("high");
    expect(severityForSimilarity(1)).toBe("high");
  });

  it("classifies just under 70% as medium", () => {
    expect(severityForSimilarity(0.6999)).toBe("medium");
  });

  it("classifies 40% through 70% inclusive as medium", () => {
    expect(severityForSimilarity(0.7)).toBe("medium");
    expect(severityForSimilarity(0.4)).toBe("medium");
    expect(severityForSimilarity(0.55)).toBe("medium");
  });

  it("classifies just under 40% and below as low", () => {
    expect(severityForSimilarity(0.3999)).toBe("low");
    expect(severityForSimilarity(0)).toBe("low");
  });
});

describe("getRowSeverity", () => {
  it("returns undefined for zero collisions -- distinct from any real severity tier", () => {
    expect(getRowSeverity([])).toBeUndefined();
  });

  it("returns low when every collision is a weak match", () => {
    expect(
      getRowSeverity([
        { ...match, similarity: 0.1 },
        { ...match, similarity: 0.35 },
      ]),
    ).toBe("low");
  });

  it("reports the highest tier present, not a blanket default", () => {
    expect(
      getRowSeverity([
        { ...match, similarity: 0.1 },
        { ...match, similarity: 0.5 },
      ]),
    ).toBe("medium");
    expect(
      getRowSeverity([
        { ...match, similarity: 0.1 },
        { ...match, similarity: 0.5 },
        { ...match, similarity: 0.9 },
      ]),
    ).toBe("high");
  });
});

describe("normalizeCollisionMatches", () => {
  it("records checked utterances with no collisions separately from unchecked rows", () => {
    const matches = normalizeCollisionMatches(
      [match],
      ["Reset password", "Unlock account"],
    );
    expect(matches["reset password"]).toEqual([match]);
    expect(matches["unlock account"]).toEqual([]);
    expect(Object.hasOwn(matches, "new question")).toBe(false);
  });
  it("normalizes source and matched text and keeps the highest score without mutating input", () => {
    const strongest = Object.freeze({ ...match, similarity: 0.9 });
    const duplicate = Object.freeze({
      ...match,
      utterance_text: " RESET PASSWORD ",
      matched_utterance_text: " HELP WITH MY PASSWORD ",
      similarity: 0.8,
    });
    const matches = Object.freeze([
      Object.freeze({ ...match }),
      strongest,
      duplicate,
    ]);
    expect(normalizeCollisionMatches(matches)).toEqual({
      "reset password": [strongest],
    });
    expect(matches).toHaveLength(3);
    expect(matches[0].similarity).toBe(0.75);
  });

  it("preserves different agents, matched texts, and sources in their original order", () => {
    const differentAgent = { ...match, matched_skill_id: "agent-2" };
    const differentText = {
      ...match,
      matched_utterance_text: "Forgot password",
    };
    const differentSource = { ...match, utterance_text: "Unlock account" };
    expect(
      normalizeCollisionMatches([
        match,
        differentAgent,
        differentText,
        differentSource,
      ]),
    ).toEqual({
      "reset password": [match, differentAgent, differentText],
      "unlock account": [differentSource],
    });
  });

  it("keeps the first match on equal scores", () => {
    expect(
      normalizeCollisionMatches([
        match,
        { ...match, matched_skill_name: "Renamed" },
      ]),
    ).toEqual({ "reset password": [match] });
  });

  it("returns independent results for each check, including an empty response", () => {
    const first = normalizeCollisionMatches([match]);
    expect(normalizeCollisionMatches([])).toEqual({});
    const next = { ...match, matched_skill_id: "agent-2" };
    expect(normalizeCollisionMatches([next])).toEqual({
      "reset password": [next],
    });
    expect(first).toEqual({ "reset password": [match] });
  });
});
