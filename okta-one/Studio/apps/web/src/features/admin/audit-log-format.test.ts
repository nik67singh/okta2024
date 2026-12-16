import { describeAuditChanges, getAuditActionLabel } from "./audit-log-format";
import { adminTranslations as t } from "./translations";

describe("getAuditActionLabel", () => {
  it("translates known actions", () => {
    expect(getAuditActionLabel("skill.update")).toBe(
      t.auditLog.actions.update(),
    );
  });

  it("labels SME grants apart from owner grants", () => {
    const smes = { smes: { added: ["a@example.com"], removed: [] } };
    const owners = { owners: { added: ["a@example.com"], removed: [] } };
    expect(getAuditActionLabel("entity_owner.grant", smes)).toBe(
      t.auditLog.actions.smeGrant(),
    );
    expect(getAuditActionLabel("entity_owner.grant", owners)).toBe(
      t.auditLog.actions.ownerGrant(),
    );
  });

  it("falls back to the raw action for unknown values", () => {
    expect(getAuditActionLabel("skill.something_new")).toBe(
      "skill.something_new",
    );
  });
});

describe("describeAuditChanges", () => {
  it("describes each stored shape", () => {
    expect(
      describeAuditChanges({
        description: { from: "Old", to: "New" },
        owners: { added: ["a@example.test"], removed: [] },
        replaced_skill_id: "sales",
        system_prompt: { changed: true },
      }),
    ).toEqual([
      t.auditLog.changes.fromTo("description", "Old", "New"),
      t.auditLog.changes.addedRemoved(
        "owners",
        "a@example.test",
        t.auditLog.changes.none(),
      ),
      t.auditLog.changes.value("replaced_skill_id", "sales"),
      t.auditLog.changes.changed("system_prompt"),
    ]);
  });

  it("shows a missing previous value as none", () => {
    expect(
      describeAuditChanges({ status: { from: null, to: "draft" } }),
    ).toEqual([
      t.auditLog.changes.fromTo("status", t.auditLog.changes.none(), "draft"),
    ]);
  });

  it("ignores changes that are not an object", () => {
    expect(describeAuditChanges(null)).toEqual([]);
    expect(describeAuditChanges(["x"])).toEqual([]);
  });
});
