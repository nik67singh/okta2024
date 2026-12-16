"use client";

import { useCallback, useEffect, useId, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Modal } from "@mui/material";
import { ThemeProvider, useTheme } from "@mui/material/styles";
import {
  Autocomplete,
  Box,
  Button,
  CircularProgress,
  Dialog,
  Link,
} from "@okta/odyssey-react-mui";
import { ArrowLeftIcon, DeleteIcon } from "@okta/odyssey-react-mui/icons";

import { DismissibleCallout } from "@/components/common/feedback";
import { ListingPageTemplate } from "@/components/common/listing";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import {
  apiClient,
  StudioApiError,
  type OktaUserSummary,
  type ReviewerEntry,
} from "@/lib/apiClient";
import { canManageReviewers } from "@/lib/capabilities";
import { isOktaEmail } from "../ownership-section";
import {
  OWNER_SEARCH_DEBOUNCE_MS,
  OWNER_SEARCH_LIMIT,
  OWNER_SEARCH_MIN_CHARACTERS,
} from "@/components/common/ownership/constants";
import type { RowSelectionState } from "../create-expert-agent-new/types";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { expertAgentsTranslations as t } from "./translations";
import { manageReviewersStyles as styles } from "./ManageReviewersPage.styles";

type DirectoryUser = OktaUserSummary & { email: string };

function getOptionLabel(user: DirectoryUser) {
  return user.fullName?.trim()
    ? `${user.fullName.trim()} (${user.email})`
    : user.email;
}

function getReviewerFeedbackLabel(
  reviewer: Pick<ReviewerEntry, "displayName" | "email">,
) {
  const name = reviewer.displayName?.trim();
  return name && name.toLowerCase() !== reviewer.email.toLowerCase()
    ? `${name} (${reviewer.email})`
    : reviewer.email;
}

function mutationError(error: unknown) {
  return error instanceof StudioApiError
    ? error.detail
    : t.reviewers.saveError();
}

export function ManageReviewersPage() {
  const router = useRouter();
  const { access, error, refresh } = useCapabilityContext();
  const isAuthorized = canManageReviewers(access);

  useEffect(() => {
    if (access && !isAuthorized) router.replace("/coworker-skills");
  }, [access, isAuthorized, router]);

  if (error) {
    return (
      <Box sx={{ p: 6 }}>
        <DismissibleCallout
          role="alert"
          severity="error"
          text={t.reviewers.accessError()}
          linkText={t.reviewers.retry()}
          onLinkClick={(event) => {
            event.preventDefault();
            void refresh();
          }}
        />
      </Box>
    );
  }

  if (!access || !isAuthorized) {
    return (
      <Box sx={{ p: 6 }}>
        <LoadingSpinner label={t.reviewers.checkingAccess()} />
      </Box>
    );
  }

  return <AuthorizedManageReviewersPage />;
}

function AuthorizedManageReviewersPage() {
  const pathname = usePathname();
  const { user } = useAuthContext();
  const queryClient = useQueryClient();
  const inputId = useId();
  const errorId = `${inputId}-lookup-error`;
  const theme = useTheme();
  const reviewersQuery = apiClient.rbac.useReviewers();
  const addMutation = apiClient.rbac.useAddReviewer();
  const removeMutation = apiClient.rbac.useRemoveReviewer();
  const batchRemoveMutation = apiClient.rbac.useBatchRemoveReviewers();
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [input, setInput] = useState("");
  const [debouncedInput, setDebouncedInput] = useState("");
  const [selectedUsers, setSelectedUsers] = useState<DirectoryUser[]>([]);
  const [addError, setAddError] = useState<string>();
  const [optionsOpen, setOptionsOpen] = useState(false);
  const [rows, setRows] = useState<ReviewerEntry[]>(
    () => reviewersQuery.data ?? [],
  );
  const [selectedReviewerIds, setSelectedReviewerIds] =
    useState<RowSelectionState>({});
  const [feedback, setFeedback] = useState<{
    severity: "error" | "success";
    text: string;
  }>();
  const pathTabId = pathname.endsWith("/all") ? "all" : "mine";
  const [activeTabId, setActiveTabId] = useState(pathTabId);

  useEffect(() => setActiveTabId(pathTabId), [pathTabId]);

  const changeTab = useCallback(
    (tabId: string) => {
      if (tabId === activeTabId || (tabId !== "mine" && tabId !== "all")) {
        return;
      }
      setActiveTabId(tabId);
      const query = window.location.search;
      window.history.pushState(
        null,
        "",
        `/coworker-skills/reviewers/${tabId}${query}`,
      );
    },
    [activeTabId],
  );

  useEffect(() => {
    if (reviewersQuery.data) setRows(reviewersQuery.data);
  }, [reviewersQuery.data]);

  const isMutating =
    addMutation.isPending ||
    removeMutation.isPending ||
    batchRemoveMutation.isPending;
  const reviewerGroups = useMemo(() => {
    const currentEmail = user?.email.trim().toLowerCase();
    const isMine = (reviewer: ReviewerEntry) =>
      reviewer.isSelf ||
      (reviewer.grantedByEmail
        ? reviewer.grantedByEmail.trim().toLowerCase() === currentEmail
        : reviewer.canRemove);
    return {
      all: rows.filter((reviewer) => !isMine(reviewer)),
      mine: rows.filter(isMine),
    };
  }, [rows, user?.email]);
  const existingEmails = useMemo(
    () => new Set(rows.map((reviewer) => reviewer.email.trim().toLowerCase())),
    [rows],
  );
  const selectedRows = useMemo(
    () =>
      Object.fromEntries(
        rows
          .filter(
            (reviewer) =>
              reviewer.canRemove && selectedReviewerIds[reviewer.userId],
          )
          .map((reviewer) => [reviewer.userId, true]),
      ),
    [rows, selectedReviewerIds],
  );
  const selectedIds = Object.keys(selectedRows);

  const search = input.trim();
  const hasSearch = search.length >= OWNER_SEARCH_MIN_CHARACTERS;
  const isSearchReady = hasSearch && search === debouncedInput;
  useEffect(() => {
    const timer = window.setTimeout(
      () => setDebouncedInput(search),
      OWNER_SEARCH_DEBOUNCE_MS,
    );
    return () => window.clearTimeout(timer);
  }, [search]);

  const directoryQuery = apiClient.users.useSearch(
    { q: isSearchReady ? search : undefined, limit: OWNER_SEARCH_LIMIT },
    { enabled: isSearchReady, retry: false, refetchOnWindowFocus: false },
  );
  const isSearching =
    (hasSearch && !isSearchReady) || directoryQuery.isFetching;
  const hasSearchError = isSearchReady && directoryQuery.isError;
  const searchOptions = useMemo(() => {
    const byEmail = new Map<string, DirectoryUser>();
    const users =
      isSearchReady && !hasSearchError
        ? (directoryQuery.data?.users ?? [])
        : [];
    for (const user of users) {
      const email = user.email?.trim().toLowerCase();
      if (!email || !isOktaEmail(email) || byEmail.has(email)) continue;
      byEmail.set(email, { ...user, email });
    }
    return [...byEmail.values()];
  }, [directoryQuery.data, hasSearchError, isSearchReady]);
  const selectedEmails = useMemo(
    () => new Set(selectedUsers.map((user) => user.email)),
    [selectedUsers],
  );
  const isOptionDisabled = useCallback(
    (user: DirectoryUser) =>
      existingEmails.has(user.email) || selectedEmails.has(user.email),
    [existingEmails, selectedEmails],
  );
  const options = useMemo(
    () => [
      ...new Map(
        [...searchOptions, ...selectedUsers].map((user) => [user.email, user]),
      ).values(),
    ],
    [searchOptions, selectedUsers],
  );
  const selections = useMemo(
    () => selectedUsers.filter((user) => !existingEmails.has(user.email)),
    [existingEmails, selectedUsers],
  );
  const focusPicker = useCallback((node: HTMLDivElement | null) => {
    node?.querySelector<HTMLInputElement>("input")?.focus();
  }, []);

  const pickerTheme = useMemo(
    () => ({
      ...theme,
      components: {
        ...theme.components,
        MuiAutocomplete: {
          ...theme.components?.MuiAutocomplete,
          defaultProps: {
            ...theme.components?.MuiAutocomplete?.defaultProps,
            getOptionDisabled: isOptionDisabled,
            loadingText: (
              <span aria-hidden="true">{t.reviewers.searching()}</span>
            ),
            open: optionsOpen,
            onOpen: () => setOptionsOpen(true),
            onClose: () => setOptionsOpen(false),
          },
        },
      },
    }),
    [isOptionDisabled, optionsOpen, theme],
  );
  const refresh = useCallback(async () => {
    await queryClient.invalidateQueries({
      queryKey: ["studio", "rbac", "reviewers"],
    });
    const result = await reviewersQuery.refetch();
    if (result.data) setRows(result.data);
  }, [queryClient, reviewersQuery]);

  const addReviewers = async () => {
    if (!selections.length || isMutating) return;
    setFeedback(undefined);
    setAddError(undefined);
    const emails = selections.map((reviewer) => reviewer.email);
    const selectedByEmail = new Map(
      selections.map((reviewer) => [reviewer.email, reviewer]),
    );
    try {
      const result = await addMutation.addReviewer({ emails });
      const addedRows = result.reviewers.map((reviewer) => {
        const selected = selectedByEmail.get(reviewer.email);
        return {
          canRemove: true,
          displayName:
            reviewer.displayName ?? selected?.fullName ?? reviewer.email,
          email: reviewer.email,
          grantedAt: new Date().toISOString(),
          grantedByEmail: user?.email ?? null,
          isSelf: false,
          status: "active",
          userId: reviewer.userId,
        } satisfies ReviewerEntry;
      });
      setRows((current) => [
        ...current,
        ...addedRows.filter(
          (reviewer) =>
            !current.some((existing) => existing.userId === reviewer.userId),
        ),
      ]);
      setSelectedUsers([]);
      setInput("");
      setOptionsOpen(false);
      const message = t.reviewers.addedSuccess(
        addedRows.map(getReviewerFeedbackLabel),
      );
      setFeedback({ severity: "success", text: message });
      setIsAddOpen(false);
      await refresh();
    } catch (error) {
      setAddError(mutationError(error));
    }
  };

  const removeReviewers = useCallback(
    async (userIds: string[]) => {
      if (!userIds.length || isMutating) return;
      const removedReviewers = rows
        .filter((reviewer) => userIds.includes(reviewer.userId))
        .map(getReviewerFeedbackLabel);
      setFeedback(undefined);
      try {
        if (userIds.length === 1) {
          await removeMutation.removeReviewer(userIds[0]);
        } else {
          await batchRemoveMutation.batchRemoveReviewers({ userIds });
        }
        setRows((current) =>
          current.filter((reviewer) => !userIds.includes(reviewer.userId)),
        );
        setSelectedReviewerIds({});
        const message = t.reviewers.removedSuccess(removedReviewers);
        setFeedback({ severity: "success", text: message });
        await refresh();
      } catch (error) {
        setFeedback({ severity: "error", text: mutationError(error) });
        await refresh();
      }
    },
    [batchRemoveMutation, isMutating, refresh, removeMutation, rows],
  );

  const columns = useMemo(
    () => [
      {
        accessor: (reviewer: ReviewerEntry) =>
          reviewer.displayName || reviewer.email,
        header: t.reviewers.nameColumn(),
        grow: 1,
        id: "displayName",
        minSize: 180,
      },
      {
        accessor: (reviewer: ReviewerEntry) => reviewer.email,
        grow: 2,
        header: t.reviewers.emailColumn(),
        id: "email",
        minSize: 260,
      },
      {
        align: "center" as const,
        grow: false,
        header: "",
        id: "actions",
        renderCell: (reviewer: ReviewerEntry) =>
          reviewer.canRemove ? (
            <Button
              ariaLabel={t.reviewers.removeAria(reviewer.email)}
              isDisabled={isMutating}
              startIcon={<DeleteIcon />}
              variant="floating"
              onClick={() => void removeReviewers([reviewer.userId])}
            />
          ) : null,
        size: 176,
      },
    ],
    [isMutating, removeReviewers],
  );
  const tableSearch = useMemo(
    () => ({
      label: t.reviewers.search(),
      matcher: (reviewer: ReviewerEntry, value: string) =>
        [reviewer.displayName, reviewer.email, reviewer.grantedByEmail]
          .filter(Boolean)
          .some((text) => text!.toLowerCase().includes(value.toLowerCase())),
    }),
    [],
  );
  const tableConfig = useCallback(
    (tabRows: ReviewerEntry[]) => ({
      columns,
      emptyState: {
        description: t.reviewers.emptyDescription(),
        title: t.reviewers.empty(),
      },
      errorState: {
        description: t.reviewers.loadError(),
        primaryAction: {
          label: t.reviewers.retry(),
          onClick: () => void reviewersQuery.refetch(),
        },
        title: t.reviewers.loadError(),
      },
      getRowId: (reviewer: ReviewerEntry) => reviewer.userId,
      hasSelectionActions: false,
      isRowSelectionDisabled: (reviewer: ReviewerEntry) => !reviewer.canRemove,
      pagination: { pageSize: 10 },
      search: tableSearch,
      selection: {
        onChange: setSelectedReviewerIds,
        selectedRowIds: selectedRows,
      },
      source: {
        error: reviewersQuery.error,
        isLoading: reviewersQuery.isLoading,
        onRefresh: reviewersQuery.refetch,
        rows: tabRows,
        type: "data" as const,
      },
    }),
    [columns, reviewersQuery, tableSearch, selectedRows],
  );

  return (
    <>
      <ListingPageTemplate<ReviewerEntry>
        breadcrumbs={
          <Link href="/coworker-skills">
            <ArrowLeftIcon aria-hidden="true" />
            {t.reviewers.backToSkills()}
          </Link>
        }
        description={t.reviewers.description()}
        notice={
          feedback ? (
            <DismissibleCallout
              closeLabel={t.reviewers.dismissFeedback()}
              role={feedback.severity === "error" ? "alert" : "status"}
              severity={feedback.severity}
              text={feedback.text}
              onClose={() => setFeedback(undefined)}
            />
          ) : null
        }
        primaryAction={{
          isDisabled: isMutating,
          label: t.reviewers.add(),
          onClick: () => setIsAddOpen(true),
        }}
        secondaryActions={[
          {
            isDisabled: !selectedIds.length || isMutating,
            label: t.reviewers.removeSelected(),
            onClick: () => void removeReviewers(selectedIds),
          },
        ]}
        tabs={[
          {
            ...tableConfig(reviewerGroups.mine),
            id: "mine",
            label: t.reviewers.myReviewers(),
          },
          {
            ...tableConfig(reviewerGroups.all),
            id: "all",
            label: t.reviewers.allReviewers(),
          },
        ]}
        activeTabId={activeTabId}
        onTabChange={changeTab}
        title={`${t.reviewers.title()}(${rows.length})`}
      />

      <Dialog
        isOpen={isAddOpen}
        title={t.reviewers.addTitle()}
        onClose={() => {
          if (!isMutating) setIsAddOpen(false);
          setAddError(undefined);
        }}
        primaryCallToActionComponent={
          <Button
            isDisabled={!selections.length || isMutating}
            label={addMutation.isPending ? undefined : t.reviewers.add()}
            startIcon={addMutation.isPending ? <CircularProgress /> : undefined}
            variant="primary"
            onClick={() => void addReviewers()}
          />
        }
        secondaryCallToActionComponent={
          <Button
            isDisabled={isMutating}
            label={t.reviewers.cancel()}
            variant="secondary"
            onClick={() => setIsAddOpen(false)}
          />
        }
      >
        <Box sx={styles.addDialogContent}>
          {addError ? (
            <DismissibleCallout
              closeLabel={t.reviewers.dismissFeedback()}
              role="alert"
              severity="error"
              text={addError}
              onClose={() => setAddError(undefined)}
            />
          ) : null}
          {hasSearchError ? (
            <div id={errorId}>
              <DismissibleCallout
                role="alert"
                severity="error"
                text={t.reviewers.lookupError()}
                linkText={t.reviewers.retry()}
                onLinkClick={(event) => {
                  event.preventDefault();
                  if (!directoryQuery.isFetching) void directoryQuery.refetch();
                }}
              />
            </div>
          ) : null}
          <div ref={focusPicker}>
            <ThemeProvider theme={pickerTheme}>
              <Autocomplete<DirectoryUser, true, false>
                id={inputId}
                ariaDescribedBy={hasSearchError ? errorId : undefined}
                filterOptions={() => searchOptions}
                getIsOptionEqualToValue={(option, value) =>
                  option.email === value.email
                }
                getOptionLabel={getOptionLabel}
                hasMultipleChoices
                hint={t.reviewers.searchPrompt()}
                inputValue={input}
                isCustomValueAllowed={false}
                isDisabled={isMutating}
                isFullWidth
                isLoading={isSearching}
                label={t.reviewers.searchByEmail()}
                noOptionsText={
                  !hasSearch
                    ? t.reviewers.searchPrompt()
                    : hasSearchError
                      ? t.reviewers.lookupError()
                      : t.reviewers.noUsers()
                }
                options={options}
                value={selections}
                onInputChange={(_event, value, reason) => {
                  if (reason === "input" || reason === "clear") setInput(value);
                }}
                onChange={(_event, values, reason, details) => {
                  if (
                    reason === "selectOption" &&
                    details &&
                    isOptionDisabled(details.option)
                  )
                    return;
                  setSelectedUsers(values);
                  setInput("");
                  if (reason === "selectOption") setOptionsOpen(false);
                }}
              />
            </ThemeProvider>
          </div>
          <span
            className="sr-only"
            role="status"
            aria-atomic="true"
            aria-live="polite"
          >
            {isSearching ? t.reviewers.searching() : ""}
          </span>
        </Box>
      </Dialog>
      <Modal
        disableEscapeKeyDown
        hideBackdrop
        open={removeMutation.isPending || batchRemoveMutation.isPending}
        sx={styles.pageLoader}
      >
        <div tabIndex={-1}>
          <LoadingSpinner label={t.reviewers.removing()} />
        </div>
      </Modal>
    </>
  );
}
