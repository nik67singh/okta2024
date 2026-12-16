import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Box,
  Button,
  Heading4,
  MenuButton,
  MenuItem,
  Status,
  Toast,
  ToastStack,
} from "@okta/odyssey-react-mui";
import { DataView, type DataGetDataType } from "@okta/odyssey-react-mui/labs";
import { MoreIcon } from "@okta/odyssey-react-mui/icons";
import { SUCCESS_TOAST_AUTO_DISMISS_MS } from "@/components/common/feedback";
import { isOktaEmail, ownerFromEmail, type OwnershipUser } from "./owners";
import type { OwnershipCopy } from "./types";
import { defineOwnershipStepStyles as styles } from "./DefineOwnershipStep.styles";
import { AddOwnersDialog } from "./AddOwnersDialog";

type RowSelectionState = Record<string, boolean>;

export type DefineOwnershipStepProps = {
  copy: OwnershipCopy;
  // The signed-in user, prefilled as the primary owner when it's an Okta address.
  currentUserEmail?: string;
  // Hide the step's own title and description when the wizard header already shows them.
  showHeader?: boolean;
  owners: OwnershipUser[];
  onOwnersChange: (owners: OwnershipUser[]) => void;
  pageSize?: number;
};

const DEFAULT_PAGE_SIZE = 5;

type OwnerRow = {
  email: string;
  id: string;
  isPrimary: boolean;
  name: string;
};

function getOwnerRows(owners: OwnershipUser[]): OwnerRow[] {
  return owners.map((owner) => ({
    email: owner.email,
    id: owner.id,
    isPrimary: owner.isCreator === true,
    name: owner.name,
  }));
}

export function DefineOwnershipStep({
  copy,
  owners,
  onOwnersChange,
  pageSize = DEFAULT_PAGE_SIZE,
  currentUserEmail,
  showHeader = true,
}: DefineOwnershipStepProps) {
  const t = { ownership: copy };
  const [isAddDialogOpen, setIsAddDialogOpen] = useState(false);
  const [ownerSuccess, setOwnerSuccess] = useState<string>();
  const [filteredRowsCount, setFilteredRowsCount] = useState(0);
  const [selectedOwnerIds, setSelectedOwnerIds] = useState<RowSelectionState>(
    {},
  );

  useEffect(() => {
    if (
      !currentUserEmail ||
      !isOktaEmail(currentUserEmail) ||
      owners.some((owner) => owner.isCreator)
    ) {
      return;
    }

    onOwnersChange([
      ownerFromEmail(currentUserEmail, { isCreator: true }),
      ...owners,
    ]);
  }, [currentUserEmail, onOwnersChange, owners]);

  const rows = useMemo(() => getOwnerRows(owners), [owners]);

  useEffect(() => {
    setFilteredRowsCount(rows.length);
  }, [rows.length]);
  const selectedRows = useMemo(
    () =>
      Object.fromEntries(
        rows
          .filter((row) => selectedOwnerIds[row.id] && !row.isPrimary)
          .map((row) => [row.id, true]),
      ),
    [rows, selectedOwnerIds],
  );

  const getData = useCallback(
    async ({
      page = 1,
      resultsPerPage = pageSize,
      search,
    }: DataGetDataType) => {
      const normalizedSearch = search?.trim().toLowerCase() ?? "";
      const matchingRows = normalizedSearch
        ? rows.filter((row) =>
            `${row.name} ${row.email}`.toLowerCase().includes(normalizedSearch),
          )
        : rows;
      await Promise.resolve();
      setFilteredRowsCount((currentCount) =>
        currentCount === matchingRows.length
          ? currentCount
          : matchingRows.length,
      );
      const start = (page - 1) * resultsPerPage;
      return matchingRows.slice(start, start + resultsPerPage);
    },
    [rows],
  );

  const columns = useMemo(
    () => [
      {
        accessorKey: "name",
        enableSorting: true,
        grow: 1,
        header: t.ownership.columns.name(),
        minSize: 220,
        size: 260,
      },
      {
        accessorKey: "email",
        enableSorting: true,
        grow: 1,
        header: t.ownership.columns.email(),
        minSize: 220,
        size: 260,
      },
      {
        Cell: ({ row }: { row: { original: OwnerRow } }) =>
          row.original.isPrimary ? (
            <Status
              label={t.ownership.primary()}
              severity="info"
              variant="pill"
            />
          ) : null,
        accessorKey: "isPrimary",
        grow: 1,
        header: "",
        minSize: 220,
        size: 260,
      },
    ],
    [],
  );

  const openAddDialog = useCallback(() => {
    setIsAddDialogOpen(true);
  }, []);

  const closeAddDialog = useCallback(() => {
    setIsAddDialogOpen(false);
  }, []);

  const handleRowSelectionChange = useCallback(
    (selection: RowSelectionState) => {
      setSelectedOwnerIds(selection);
    },
    [],
  );

  const addOwners = useCallback(
    (newOwners: OwnershipUser[]) => {
      if (!newOwners.length) return;
      onOwnersChange([...owners, ...newOwners]);
      setIsAddDialogOpen(false);
      setOwnerSuccess(
        newOwners.length === 1
          ? t.ownership.added(newOwners[0])
          : t.ownership.addedMultiple(newOwners.length),
      );
    },
    [onOwnersChange, owners],
  );

  const removeOwner = useCallback(
    (ownerId: string) => {
      const removedOwner = owners.find((owner) => owner.id === ownerId);
      onOwnersChange(owners.filter((owner) => owner.id !== ownerId));
      if (removedOwner) setOwnerSuccess(t.ownership.removed(removedOwner));
    },
    [onOwnersChange, owners],
  );

  const removeSelectedOwners = useCallback(() => {
    const removedOwners = owners.filter(
      (owner) => !owner.isCreator && selectedOwnerIds[owner.id],
    );
    onOwnersChange(
      owners.filter((owner) => owner.isCreator || !selectedOwnerIds[owner.id]),
    );
    setSelectedOwnerIds({});
    if (removedOwners.length === 1) {
      setOwnerSuccess(t.ownership.removed(removedOwners[0]));
    } else if (removedOwners.length > 1) {
      setOwnerSuccess(t.ownership.removedMultiple(removedOwners.length));
    }
  }, [onOwnersChange, owners, selectedOwnerIds]);

  const renderRowActions = useCallback(
    (row?: OwnerRow) => {
      if (!row || row.isPrimary) return <></>;

      return (
        <>
          <MenuButton
            ariaLabel={t.ownership.removeOwner(row.name)}
            buttonVariant="floating"
            endIcon={<MoreIcon />}
            menuAlignment="right"
            size="small"
          >
            <MenuItem
              onClick={() => removeOwner(row.id)}
              variant="destructive"
            >
              {t.ownership.remove()}
            </MenuItem>
          </MenuButton>
        </>
      );
    },
    [removeOwner],
  );

  return (
    <Box
      data-testid="define-ownership-step"
      sx={styles.root}
    >
      {showHeader ? (
        <Box sx={styles.header}>
          <Heading4>{t.ownership.title()}</Heading4>
          <Box sx={styles.description}>{t.ownership.description()}</Box>
        </Box>
      ) : null}
      <Box sx={styles.sectionHeaderRow}>
        <Box sx={styles.sectionHeader}>
          <Heading4>{t.ownership.ownersTitle(owners.length)}</Heading4>
          <Box sx={styles.description}>{t.ownership.ownersDescription()}</Box>
        </Box>
        <Box sx={styles.tableActions}>
          <Button
            isDisabled={!Object.keys(selectedRows).length}
            label={t.ownership.remove()}
            onClick={removeSelectedOwners}
            variant="secondary"
          />
          <Button
            label={t.ownership.add()}
            onClick={openAddDialog}
            variant="primary"
          />
        </Box>
      </Box>
      {ownerSuccess ? (
        <ToastStack>
          <Toast
            autoHideDuration={SUCCESS_TOAST_AUTO_DISMISS_MS}
            isVisible
            onHide={() => setOwnerSuccess(undefined)}
            role="status"
            severity="success"
            text={ownerSuccess}
          />
        </ToastStack>
      ) : null}
      <DataView<OwnerRow>
        availableLayouts={["table"]}
        getData={getData}
        getRowId={(row) => row.id}
        hasPagination
        hasRowSelection
        hasSearch
        initialLayout="table"
        isEmpty={false}
        isRowSelectionDisabled={(row) => row.isPrimary}
        onRowSelectionChange={handleRowSelectionChange}
        rowSelection={selectedRows}
        resultsPerPage={pageSize}
        searchFieldLabel={t.ownership.search()}
        tableLayoutOptions={{
          columns,
          hasColumnResizing: true,
          hasSorting: true,
          rowActionButtons: renderRowActions,
        }}
        totalRows={filteredRowsCount}
      />
      {isAddDialogOpen ? (
        <AddOwnersDialog
          copy={copy}
          owners={owners}
          onAdd={addOwners}
          onClose={closeAddDialog}
        />
      ) : null}
    </Box>
  );
}
