"use client";

import { useMemo, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Box, Button, TextField } from "@okta/odyssey-react-mui";
import type { ListingColumn } from "@/components/common/listing";
import { ListingTableSection } from "@/components/common/listing/organisms/ListingTableSection";
import { apiClient, type SuperAdminEntry } from "@/lib/apiClient";
import { getAdminErrorText } from "../admin-errors";
import { adminTranslations as t } from "../translations";
import { adminStyles as styles } from "../styles";
import { ConfirmActionDialog } from "./ConfirmActionDialog";
import type { ActionNotice } from "./useActionNotice";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+$/;

type SuperAdminsTabProps = { onNotice: (notice: ActionNotice) => void };

function displayName(admin: SuperAdminEntry) {
  return admin.displayName?.trim() || admin.email;
}

export function SuperAdminsTab({ onNotice }: SuperAdminsTabProps) {
  const queryClient = useQueryClient();
  const adminsQuery = apiClient.rbac.useSuperAdmins();
  const grant = apiClient.rbac.useGrantSuperAdmin();
  const revoke = apiClient.rbac.useRevokeSuperAdmin();
  const [email, setEmail] = useState("");
  const [emailError, setEmailError] = useState<string>();
  const [target, setTarget] = useState<SuperAdminEntry>();
  const [revokeError, setRevokeError] = useState<string>();

  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: ["studio", "rbac"] });

  const submitGrant = async (event: FormEvent) => {
    event.preventDefault();
    const normalized = email.trim().toLowerCase();
    if (!EMAIL_PATTERN.test(normalized)) {
      setEmailError(t.superAdmins.invalidEmail());
      return;
    }
    setEmailError(undefined);
    try {
      const result = await grant.grantSuperAdmin(normalized);
      onNotice({
        severity: "success",
        text: result.granted
          ? t.superAdmins.granted(normalized)
          : t.superAdmins.alreadyAdmin(normalized),
      });
      setEmail("");
    } catch (error) {
      onNotice({ severity: "error", text: getAdminErrorText(error) });
    } finally {
      await refresh();
    }
  };

  const confirmRevoke = async () => {
    if (!target) return;
    setRevokeError(undefined);
    try {
      await revoke.revokeSuperAdmin(target.userId);
      onNotice({
        severity: "success",
        text: t.superAdmins.revoked(displayName(target)),
      });
      setTarget(undefined);
    } catch (error) {
      setRevokeError(getAdminErrorText(error));
    } finally {
      await refresh();
    }
  };

  const columns = useMemo<ListingColumn<SuperAdminEntry>[]>(
    () => [
      {
        accessor: (admin) => displayName(admin),
        header: t.superAdmins.columns.name(),
        id: "name",
        grow: 1,
        minSize: 200,
        renderCell: (admin) =>
          admin.isSelf
            ? `${displayName(admin)} ${t.common.you()}`
            : displayName(admin),
      },
      {
        accessor: (admin) => admin.email,
        header: t.superAdmins.columns.email(),
        id: "email",
        grow: 1,
        minSize: 220,
      },
      {
        accessor: (admin) => admin.grantedByEmail ?? "",
        header: t.superAdmins.columns.grantedBy(),
        id: "grantedBy",
        grow: 1,
        minSize: 200,
        renderCell: (admin) => admin.grantedByEmail ?? t.common.notAvailable(),
      },
      {
        accessor: (admin) => admin.grantedAt ?? "",
        header: t.superAdmins.columns.grantedAt(),
        id: "grantedAt",
        grow: false,
        minSize: 140,
        renderCell: (admin) =>
          admin.grantedAt
            ? new Date(admin.grantedAt).toLocaleDateString()
            : t.common.notAvailable(),
        sortValue: (admin) =>
          admin.grantedAt ? new Date(admin.grantedAt).getTime() : null,
      },
      {
        enableSorting: false,
        header: "",
        id: "actions",
        grow: false,
        width: 120,
        renderCell: (admin) => (
          <Button
            // You cannot remove yourself; the server refuses it too.
            isDisabled={admin.isSelf}
            label={t.superAdmins.revoke()}
            onClick={() => setTarget(admin)}
            size="small"
            variant="floating"
          />
        ),
      },
    ],
    [],
  );

  return (
    <>
      <form
        noValidate
        onSubmit={(event) => void submitGrant(event)}
      >
        <Box sx={styles.inlineForm}>
          <TextField
            errorMessage={emailError}
            label={t.superAdmins.emailLabel()}
            onChange={(event) => setEmail(event.target.value)}
            type="email"
            value={email}
          />
          <Button
            isDisabled={grant.isPending}
            label={t.superAdmins.grant()}
            type="submit"
            variant="primary"
          />
        </Box>
      </form>
      <ListingTableSection<SuperAdminEntry, SuperAdminEntry[]>
        config={{
          columns,
          density: "comfortable",
          emptyState: {
            description: t.superAdmins.emptyDescription(),
            title: t.superAdmins.emptyTitle(),
          },
          errorState: {
            description: t.common.loadError(),
            title: t.superAdmins.title(),
          },
          getRowId: (admin) => admin.userId,
          source: {
            selectRows: (data) => data,
            type: "query",
            useList: () => adminsQuery,
          },
        }}
      />
      <ConfirmActionDialog
        body={t.superAdmins.revokeBody()}
        confirmLabel={t.superAdmins.revoke()}
        errorText={revokeError}
        isDestructive
        isOpen={Boolean(target)}
        isPending={revoke.isPending}
        onCancel={() => {
          setTarget(undefined);
          setRevokeError(undefined);
        }}
        onConfirm={() => void confirmRevoke()}
        title={t.superAdmins.revokeTitle(target ? displayName(target) : "")}
      />
    </>
  );
}
