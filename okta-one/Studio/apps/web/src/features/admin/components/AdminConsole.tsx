"use client";

import { useCallback, useState } from "react";
import { Callout, Tabs } from "@okta/odyssey-react-mui";
import { PageTemplate } from "@okta/odyssey-react-mui/labs";
import { DismissibleCallout } from "@/components/common/feedback";
import { useCapabilityContext } from "@/providers/Capability";
import { adminTranslations as t } from "../translations";
import { AuditLogTab } from "./AuditLogTab";
import { LifecycleTab } from "./LifecycleTab";
import { OwnersTab } from "./OwnersTab";
import { SuperAdminsTab } from "./SuperAdminsTab";
import { useActionNotice } from "./useActionNotice";

type AdminTab = "lifecycle" | "super-admins" | "owners" | "audit-log";

/**
 * The Super Admin console: one place for the privileged tasks that used to need backend
 * calls. Nothing else in Studio changes; this page is the only home for these actions.
 *
 * Hiding the nav item and rendering nothing for non-admins is courtesy, not security: every
 * route behind these actions requires a Super Admin on the server.
 */
export function AdminConsole() {
  const { isLoading, isSuperAdmin } = useCapabilityContext();
  const { clearNotice, notice, setNotice } = useActionNotice();
  const [tab, setTab] = useState<AdminTab>("lifecycle");
  const [ownersSkillId, setOwnersSkillId] = useState("");

  const manageOwners = useCallback(
    (skillId: string) => {
      setOwnersSkillId(skillId);
      setTab("owners");
      clearNotice();
    },
    [clearNotice],
  );

  if (isLoading) return null;

  if (!isSuperAdmin) {
    return (
      <Callout
        role="alert"
        severity="error"
        text={t.denied.text()}
        title={t.denied.title()}
      />
    );
  }

  return (
    <PageTemplate
      description={t.page.description()}
      isFullWidth
      title={t.page.title()}
    >
      {notice ? (
        <DismissibleCallout
          closeLabel={t.common.cancel()}
          onClose={clearNotice}
          role={notice.severity === "error" ? "alert" : "status"}
          severity={notice.severity}
          text={notice.text}
        />
      ) : null}
      <Tabs
        ariaLabel={t.tabs.ariaLabel()}
        onChange={(_, value) => {
          setTab(value as AdminTab);
          clearNotice();
        }}
        tabs={[
          {
            children:
              tab === "lifecycle" ? (
                <LifecycleTab
                  onManageOwners={manageOwners}
                  onNotice={setNotice}
                />
              ) : null,
            label: t.tabs.lifecycle(),
            value: "lifecycle",
          },
          {
            children:
              tab === "super-admins" ? (
                <SuperAdminsTab onNotice={setNotice} />
              ) : null,
            label: t.tabs.superAdmins(),
            value: "super-admins",
          },
          {
            children:
              tab === "owners" ? (
                <OwnersTab
                  onNotice={setNotice}
                  onSkillChange={setOwnersSkillId}
                  skillId={ownersSkillId}
                />
              ) : null,
            label: t.tabs.owners(),
            value: "owners",
          },
          {
            children: tab === "audit-log" ? <AuditLogTab /> : null,
            label: t.tabs.auditLog(),
            value: "audit-log",
          },
        ]}
        value={tab}
      />
    </PageTemplate>
  );
}
