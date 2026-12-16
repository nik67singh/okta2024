import { useState } from "react";
import {
  Box,
  Button,
  Dialog,
  Radio,
  RadioGroup,
} from "@okta/odyssey-react-mui";

import { ASSUMABLE_ROLES, type AssumedRole } from "@/lib/capabilities";
import { sidebarTranslations } from "../translations";

export function AssumeRoleDialog({
  isSubmitting,
  onAssume,
  onClose,
}: {
  isSubmitting: boolean;
  onAssume: (role: AssumedRole) => Promise<void>;
  onClose: () => void;
}) {
  const [selectedRole, setSelectedRole] = useState<AssumedRole | null>(null);

  return (
    <Dialog
      isOpen
      onClose={onClose}
      title={sidebarTranslations.account.assumeRoleTitle()}
      primaryCallToActionComponent={
        <Button
          isDisabled={!selectedRole || isSubmitting}
          label={
            isSubmitting
              ? sidebarTranslations.account.assumingRole()
              : sidebarTranslations.account.assumeRoleAction()
          }
          onClick={() => {
            if (selectedRole) void onAssume(selectedRole);
          }}
          variant="primary"
        />
      }
      secondaryCallToActionComponent={
        <Button
          isDisabled={isSubmitting}
          label={sidebarTranslations.account.cancel()}
          onClick={onClose}
          variant="secondary"
        />
      }
    >
      <Box sx={{ display: "grid", gap: 2, minWidth: "28rem" }}>
        <RadioGroup
          label={sidebarTranslations.account.assumeRoleLabel()}
          name="assume-role"
          value={selectedRole ?? undefined}
        >
          {ASSUMABLE_ROLES.map((role) => (
            <Radio
              key={role}
              isChecked={selectedRole === role}
              label={sidebarTranslations.account.assumedRoleLabel(role)}
              name="assume-role"
              value={role}
              onChange={() => setSelectedRole(role)}
            />
          ))}
        </RadioGroup>
      </Box>
    </Dialog>
  );
}
