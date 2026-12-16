"use client";

import { useMemo, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Box, Button, Select, TextField } from "@okta/odyssey-react-mui";
import type { ListingColumn } from "@/components/common/listing";
import { ListingTableSection } from "@/components/common/listing/organisms/ListingTableSection";
import { apiClient, type EntityOwnerEntry } from "@/lib/apiClient";
import { isDeactivatedSkill } from "@/types/studio-status";
import { getAdminErrorText } from "../admin-errors";
import { adminTranslations as t } from "../translations";
import { adminStyles as styles } from "../styles";
import { ConfirmActionDialog } from "./ConfirmActionDialog";
import type { ActionNotice } from "./useActionNotice";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+$/;

type OwnersTabProps = {
  onNotice: (notice: ActionNotice) => void;
  onSkillChange: (skillId: string) => void;
  skillId: string;
};

function ownerName(owner: EntityOwnerEntry) {
  return owner.displayName?.trim() || owner.email;
}

export function OwnersTab({
  onNotice,
  onSkillChange,
  skillId,
}: OwnersTabProps) {
  const queryClient = useQueryClient();
  const skillsQuery = apiClient.skills.useList();
  const skills = useMemo(
    () =>
      [...(skillsQuery.data ?? [])].sort((a, b) =>
        a.skill_name.localeCompare(b.skill_name),
      ),
    [skillsQuery.data],
  );
  const selectedSkill = skills.find((skill) => skill.skill_id === skillId);
  // The server refuses owner changes on a deactivated agent, so the UI says so up front.
  const isReadOnly = selectedSkill ? isDeactivatedSkill(selectedSkill) : false;

  const ownersQuery = apiClient.rbac.useSkillOwners(skillId);
  const add = apiClient.rbac.useAddSkillOwner();
  const remove = apiClient.rbac.useRemoveSkillOwner();
  const [email, setEmail] = useState("");
  const [emailError, setEmailError] = useState<string>();
  const [target, setTarget] = useState<EntityOwnerEntry>();
  const [removeError, setRemoveError] = useState<string>();

  const refresh = () => queryClient.invalidateQueries({ queryKey: ["studio"] });

  const submitAdd = async (event: FormEvent) => {
    event.preventDefault();
    const normalized = email.trim().toLowerCase();
    if (!EMAIL_PATTERN.test(normalized)) {
      setEmailError(t.superAdmins.invalidEmail());
      return;
    }
    setEmailError(undefined);
    try {
      const result = await add.addSkillOwner({ email: normalized, skillId });
      onNotice({
        severity: "success",
        text: result.granted
          ? t.owners.added(normalized)
          : t.owners.alreadyOwner(normalized),
      });
      setEmail("");
    } catch (error) {
      onNotice({ severity: "error", text: getAdminErrorText(error) });
    } finally {
      await refresh();
    }
  };

  const confirmRemove = async () => {
    if (!target) return;
    setRemoveError(undefined);
    try {
      await remove.removeSkillOwner({ skillId, userId: target.userId });
      onNotice({
        severity: "success",
        text: t.owners.removed(ownerName(target)),
      });
      setTarget(undefined);
    } catch (error) {
      setRemoveError(getAdminErrorText(error));
    } finally {
      await refresh();
    }
  };

  const columns = useMemo<ListingColumn<EntityOwnerEntry>[]>(
    () => [
      {
        accessor: (owner) => ownerName(owner),
        header: t.owners.columns.name(),
        id: "name",
        grow: 1,
        minSize: 200,
      },
      {
        accessor: (owner) => owner.email,
        header: t.owners.columns.email(),
        id: "email",
        grow: 1,
        minSize: 220,
      },
      {
        accessor: (owner) => owner.status,
        header: t.owners.columns.status(),
        id: "status",
        grow: false,
        minSize: 120,
      },
      {
        enableSorting: false,
        header: "",
        id: "actions",
        grow: false,
        width: 120,
        renderCell: (owner) => (
          <Button
            isDisabled={isReadOnly}
            label={t.owners.remove()}
            onClick={() => setTarget(owner)}
            size="small"
            variant="floating"
          />
        ),
      },
    ],
    [isReadOnly],
  );

  return (
    <>
      <Box sx={styles.inlineForm}>
        <Select
          hasMultipleChoices={false}
          label={t.owners.agentLabel()}
          onChange={(event) => onSkillChange(String(event.target.value ?? ""))}
          options={skills.map((skill) => ({
            text: skill.skill_name,
            value: skill.skill_id,
          }))}
          value={skillId}
        />
      </Box>
      {!skillId ? (
        <Box sx={styles.hint}>{t.owners.chooseAgent()}</Box>
      ) : (
        <>
          {isReadOnly ? (
            <Box
              role="status"
              sx={styles.hint}
            >
              {t.owners.readOnly()}
            </Box>
          ) : (
            <form
              noValidate
              onSubmit={(event) => void submitAdd(event)}
            >
              <Box sx={styles.inlineForm}>
                <TextField
                  errorMessage={emailError}
                  label={t.owners.emailLabel()}
                  onChange={(event) => setEmail(event.target.value)}
                  type="email"
                  value={email}
                />
                <Button
                  isDisabled={add.isPending}
                  label={t.owners.add()}
                  type="submit"
                  variant="primary"
                />
              </Box>
            </form>
          )}
          <ListingTableSection<EntityOwnerEntry, EntityOwnerEntry[]>
            config={{
              columns,
              density: "comfortable",
              emptyState: {
                description: t.owners.emptyDescription(),
                title: t.owners.emptyTitle(),
              },
              errorState: {
                description: t.common.loadError(),
                title: t.owners.emptyTitle(),
              },
              getRowId: (owner) => owner.userId,
              source: {
                selectRows: (data) => data,
                type: "query",
                useList: () => ownersQuery,
              },
            }}
          />
        </>
      )}
      <ConfirmActionDialog
        body={t.owners.removeBody()}
        confirmLabel={t.owners.remove()}
        errorText={removeError}
        isDestructive
        isOpen={Boolean(target)}
        isPending={remove.isPending}
        onCancel={() => {
          setTarget(undefined);
          setRemoveError(undefined);
        }}
        onConfirm={() => void confirmRemove()}
        title={t.owners.removeTitle(target ? ownerName(target) : "")}
      />
    </>
  );
}
