import { useCallback, useEffect, useId, useMemo, useState } from "react";
import { ThemeProvider, useTheme } from "@mui/material/styles";
import { Autocomplete, Box, Button, Dialog } from "@okta/odyssey-react-mui";
import { apiClient, type OktaUserSummary } from "@/lib/apiClient";
import { DismissibleCallout } from "@/components/common/feedback";
import { isOktaEmail, ownerFromEmail, type OwnershipUser } from "./owners";
import {
  OWNER_SEARCH_DEBOUNCE_MS,
  OWNER_SEARCH_LIMIT,
  OWNER_SEARCH_MIN_CHARACTERS,
} from "./constants";
import type { OwnershipCopy } from "./types";
import { defineOwnershipStepStyles as styles } from "./DefineOwnershipStep.styles";

type DirectoryOwner = OktaUserSummary & { email: string };

function getOptionLabel(owner: OktaUserSummary) {
  return owner.fullName?.trim()
    ? `${owner.fullName.trim()} (${owner.email})`
    : (owner.email ?? "");
}

export function AddOwnersDialog({
  copy,
  owners,
  onAdd,
  onClose,
}: {
  copy: OwnershipCopy;
  owners: readonly OwnershipUser[];
  onAdd: (owners: OwnershipUser[]) => void;
  onClose: () => void;
}) {
  const inputId = useId();
  const theme = useTheme();
  const loadingMessage = copy.searching();
  const errorId = `${inputId}-lookup-error`;
  const [input, setInput] = useState("");
  const [debouncedInput, setDebouncedInput] = useState("");
  const [selectedUsers, setSelectedUsers] = useState<DirectoryOwner[]>([]);
  const [optionsOpen, setOptionsOpen] = useState(false);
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

  const query = apiClient.users.useSearch(
    { q: isSearchReady ? search : undefined, limit: OWNER_SEARCH_LIMIT },
    { enabled: isSearchReady, retry: false, refetchOnWindowFocus: false },
  );
  const isLoading = (hasSearch && !isSearchReady) || query.isFetching;
  const hasError = isSearchReady && query.isError;
  const existingEmails = useMemo(
    () => new Set(owners.map((owner) => owner.email.trim().toLowerCase())),
    [owners],
  );
  const searchOptions = useMemo(() => {
    const byEmail = new Map<string, DirectoryOwner>();
    const users = isSearchReady && !hasError ? (query.data?.users ?? []) : [];
    for (const user of users) {
      const email = user.email?.trim().toLowerCase();
      if (!email || !isOktaEmail(email) || byEmail.has(email)) continue;
      byEmail.set(email, { ...user, email });
    }
    return [...byEmail.values()];
  }, [hasError, isSearchReady, query.data]);
  const options = useMemo(
    () => [
      ...new Map(
        [...searchOptions, ...selectedUsers].map((user) => [user.email, user]),
      ).values(),
    ],
    [searchOptions, selectedUsers],
  );
  const selectedEmails = useMemo(
    () => new Set(selectedUsers.map((user) => user.email)),
    [selectedUsers],
  );
  const isOptionDisabled = useCallback(
    (user: DirectoryOwner) =>
      existingEmails.has(user.email) || selectedEmails.has(user.email),
    [existingEmails, selectedEmails],
  );
  // Odyssey does not expose these MUI props. Scope the overrides to this picker only.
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
            loadingText: <span aria-hidden="true">{loadingMessage}</span>,
            open: optionsOpen,
            onOpen: () => setOptionsOpen(true),
            onClose: () => setOptionsOpen(false),
          },
        },
      },
    }),
    [isOptionDisabled, loadingMessage, optionsOpen, theme],
  );
  const selections = useMemo(
    () => selectedUsers.filter((user) => !existingEmails.has(user.email)),
    [existingEmails, selectedUsers],
  );
  const focusInput = useCallback((node: HTMLDivElement | null) => {
    node?.querySelector<HTMLInputElement>("input")?.focus();
  }, []);
  const addOwners = () => {
    if (!selections.length) return;
    onAdd(
      selections.map((user) => ({
        ...ownerFromEmail(user.email),
        name: user.fullName?.trim() || user.email,
      })),
    );
  };

  return (
    <Dialog
      isOpen
      onClose={onClose}
      title={copy.addTitle()}
      primaryCallToActionComponent={
        <Button
          isDisabled={!selections.length}
          label={copy.addOwners()}
          onClick={addOwners}
          variant="primary"
        />
      }
      secondaryCallToActionComponent={
        <Button
          label={copy.cancel()}
          onClick={onClose}
          variant="secondary"
        />
      }
    >
      <Box sx={styles.dialogContent}>
        {hasError ? (
          <div id={errorId}>
            <DismissibleCallout
              role="alert"
              severity="error"
              text={copy.lookupError()}
              linkText={copy.retry()}
              onLinkClick={(event) => {
                event.preventDefault();
                if (!query.isFetching) void query.refetch();
              }}
            />
          </div>
        ) : null}
        <div ref={focusInput}>
          <ThemeProvider theme={pickerTheme}>
            <Autocomplete<DirectoryOwner, true, false>
              id={inputId}
              hasMultipleChoices
              isCustomValueAllowed={false}
              isFullWidth
              label={copy.lookupLabel()}
              hint={copy.addDescription()}
              ariaDescribedBy={hasError ? errorId : undefined}
              inputValue={input}
              value={selections}
              options={options}
              isLoading={isLoading}
              noOptionsText={
                !hasSearch
                  ? copy.searchPrompt()
                  : hasError
                    ? copy.lookupError()
                    : copy.noUsers()
              }
              getOptionLabel={getOptionLabel}
              getIsOptionEqualToValue={(option, value) =>
                option.email === value.email
              }
              // Keep selected results visible despite Odyssey's default selected-option filtering.
              filterOptions={() => searchOptions}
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
          aria-live="polite"
          aria-atomic="true"
        >
          {isLoading ? loadingMessage : ""}
        </span>
      </Box>
    </Dialog>
  );
}
