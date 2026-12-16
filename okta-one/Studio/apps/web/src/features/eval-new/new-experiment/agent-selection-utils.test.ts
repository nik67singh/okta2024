import type { SkillResponse } from "@/lib/apiClient";
import {
  counterpartAgents,
  matchExpectedAgents,
  uncoveredExpectedNames,
} from "./agent-selection-utils";

const skill = (overrides: Partial<SkillResponse>): SkillResponse =>
  ({
    skill_id: "id",
    skill_name: "name",
    status: "active",
    ...overrides,
  }) as SkillResponse;

const payroll = skill({
  skill_id: "payroll",
  skill_name: "Payroll",
  category_display_name: "HR",
});
const payrollClone = skill({
  skill_id: "payroll-clone",
  skill_name: "Payroll-clone",
  status: "draft",
  source_skill_id: "payroll",
  category_display_name: "HR",
});
const retired = skill({
  skill_id: "old",
  skill_name: "Legacy",
  status: "deactivated",
});
const skills = [payroll, payrollClone, retired];

describe("matchExpectedAgents", () => {
  it("selects agents by exact name and keeps their category and parent", () => {
    const { matched, missing } = matchExpectedAgents(["Payroll-clone"], skills);

    expect(missing).toEqual([]);
    expect(matched).toEqual([
      {
        skill_id: "payroll-clone",
        skill_name: "Payroll-clone",
        source_skill_id: "payroll",
        category: "HR",
      },
    ]);
  });

  it("reports names that match nothing, in the dataset's order", () => {
    const { matched, missing } = matchExpectedAgents(
      ["Unknown", "Payroll", "Other"],
      skills,
    );

    expect(matched.map((agent) => agent.skill_id)).toEqual(["payroll"]);
    expect(missing).toEqual(["Unknown", "Other"]);
  });

  it("does not match across case or spacing", () => {
    const { matched, missing } = matchExpectedAgents(
      ["payroll", "Payroll "],
      skills,
    );

    expect(matched).toEqual([]);
    expect(missing).toEqual(["payroll", "Payroll "]);
  });

  it("treats a deactivated agent as missing", () => {
    const { matched, missing } = matchExpectedAgents(["Legacy"], skills);

    expect(matched).toEqual([]);
    expect(missing).toEqual(["Legacy"]);
  });
});

describe("counterpartAgents", () => {
  it("returns the live parent of a selected clone", () => {
    const result = counterpartAgents(
      [{ source_skill_id: payrollClone.source_skill_id }],
      skills,
    );

    expect(result.map((agent) => agent.skill_id)).toEqual(["payroll"]);
  });

  it("returns nothing when no selected agent is a clone", () => {
    expect(counterpartAgents([{ source_skill_id: null }, {}], skills)).toEqual(
      [],
    );
  });

  it("skips a parent that is deactivated, since it is not in routing anyway", () => {
    const child = skill({ skill_id: "child", source_skill_id: "old" });

    expect(
      counterpartAgents(
        [{ source_skill_id: child.source_skill_id }],
        [...skills, child],
      ),
    ).toEqual([]);
  });
});

describe("counterpartAgents leaves out parents that would not be routed (BTGAI-4173)", () => {
  const clone = (parent: string) =>
    skill({ skill_id: `${parent}-clone`, source_skill_id: parent });

  it.each(["failed", "draft", "staging", "pending", "deprecated", "archived"])(
    "does not list an unselected %s parent",
    (status) => {
      // Legacy or untrimmed values the API can still return, so not limited to SkillStatus.
      const parent = skill({
        skill_id: "p",
        skill_name: "Parent",
        status: status as SkillResponse["status"],
      });

      expect(counterpartAgents([clone("p")], [parent, clone("p")])).toEqual([]);
    },
  );

  it.each(["active", " Active "])(
    "lists a live parent (status %j)",
    (status) => {
      // Legacy or untrimmed values the API can still return, so not limited to SkillStatus.
      const parent = skill({
        skill_id: "p",
        skill_name: "Parent",
        status: status as SkillResponse["status"],
      });

      expect(
        counterpartAgents([clone("p")], [parent, clone("p")]).map(
          (agent) => agent.skill_name,
        ),
      ).toEqual(["Parent"]);
    },
  );

  it("lists a non-live parent the user also ticked, since the run drops it", () => {
    const parent = skill({
      skill_id: "p",
      skill_name: "Parent",
      status: "failed",
    });

    expect(
      counterpartAgents(
        [clone("p"), { skill_id: "p", source_skill_id: null }],
        [parent, clone("p")],
      ).map((agent) => agent.skill_name),
    ).toEqual(["Parent"]);
  });

  it("never lists a deactivated parent, even when ticked", () => {
    const parent = skill({ skill_id: "p", status: "deactivated" });

    expect(
      counterpartAgents(
        [clone("p"), { skill_id: "p", source_skill_id: null }],
        [parent, clone("p")],
      ),
    ).toEqual([]);
  });
});

describe("uncoveredExpectedNames", () => {
  it("lists expected names the selection no longer contains", () => {
    expect(
      uncoveredExpectedNames(
        ["Payroll", "Benefits", "Legal"],
        [{ skill_name: "Payroll" }],
      ),
    ).toEqual(["Benefits", "Legal"]);
  });

  it("is empty when everything expected is selected, even alongside extra agents", () => {
    expect(
      uncoveredExpectedNames(
        ["Payroll"],
        [{ skill_name: "Payroll" }, { skill_name: "Extra" }],
      ),
    ).toEqual([]);
  });
});
