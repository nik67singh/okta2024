import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type CSSProperties,
  type Dispatch,
  type KeyboardEvent,
  type MouseEvent,
  type SetStateAction,
} from "react";
import { Box, Modal } from "@mui/material";
import {
  Button,
  Checkbox,
  Dialog,
  Heading4,
  IconWithTooltip,
  Link,
  Paragraph,
  Status,
} from "@okta/odyssey-react-mui";
import {
  CheckIcon,
  CloseIcon,
  DeleteIcon,
  DownloadIcon,
  EditIcon,
} from "@okta/odyssey-react-mui/icons";
import {
  DataFilters,
  type DataGetDataType,
} from "@okta/odyssey-react-mui/labs";
import { DismissibleCallout } from "@/components/common/feedback";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { PlainTextTooltip } from "@/components/common/listing";
import { ListingDataViewTable } from "@/components/common/listing/organisms/ListingDataViewTable";
import { useAuthContext } from "@/providers/Auth";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { formatDate, getDateTime } from "../../format-date";
import {
  apiClient,
  StudioApiError,
  type UtteranceResponse,
} from "@/lib/apiClient";
import type { ExpertAgentDraft } from "../create-expert-agent-new/types";
import { createExpertAgentNewTranslations as t } from "../create-expert-agent-new/translations";
import { MAX_EXPERT_AGENT_UTTERANCES } from "../create-expert-agent-new/constants";
import { editUtterancesStepStyles as styles } from "./index.styles";
import { editExpertAgentNewTranslations as editT } from "./translations";
import {
  getHighestSimilarity,
  getRowSeverity,
  severityForSimilarity,
  SEVERITY_BADGE_COLOR,
  type UtteranceCollisionMatches,
} from "./collision-matches";
import { UtteranceCollisionDetails } from "./UtteranceCollisionDetails";
import { UtteranceUpdaterCell } from "./UtteranceUpdaterCell";
import { useUtteranceTableControls } from "./use-utterance-table-controls";
import { GenerateWithAiIcon } from "../GenerateWithAiIcon";
import { deletePersistedUtterances } from "./delete-persisted-utterances";
import { useBoundedUtteranceInput } from "../use-bounded-utterance-input";

const EDIT_SEVERITY_LABEL = {
  high: () => editT.collision.high(),
  medium: () => editT.collision.medium(),
  low: () => editT.collision.low(),
} as const;

type EditUtterancesStepProps = {
  isChecking: boolean;
  collisionError?: string;
  onCheckCollisions: (draft: ExpertAgentDraft) => Promise<void>;
  context: WorkflowStepContext<ExpertAgentDraft>;
  skillId: string;
  persistedUtterances: readonly UtteranceResponse[];
  onUtteranceSaved: (utterance: UtteranceResponse) => void;
  onUtterancesDeleted: (utterances: readonly UtteranceResponse[]) => void;
  onSaveBlockedChange?: (isBlocked: boolean) => void;
  collisionMatches: UtteranceCollisionMatches;
  /** Set when the user asks to see collision details from the check toast. */
  isCollisionRevealRequested?: boolean;
  onCollisionRevealHandled?: () => void;
  onCollisionMatchesChange: Dispatch<SetStateAction<UtteranceCollisionMatches>>;
  onCollisionCheckChange: (hasChecked: boolean) => void;
};

type UtteranceRow = {
  createdBy?: UtteranceResponse["created_by"];
  lastModifiedOn?: string | null;
  lastModifiedAt: number;
  collisionRank: number;
  id: string;
  index: number;
  utterance: string;
  utteranceId?: UtteranceResponse["utterance_id"];
};

function sortUtteranceRows(
  rows: readonly UtteranceRow[],
  sort: DataGetDataType["sort"],
) {
  const sorted = [...rows];
  const activeSort = sort?.[0];
  if (!activeSort) return sorted;
  return sorted.sort((left, right) => {
    const result =
      activeSort.id === "utterance"
        ? left.utterance.localeCompare(right.utterance)
        : activeSort.id === "lastModifiedAt"
          ? left.lastModifiedAt - right.lastModifiedAt
          : left.collisionRank - right.collisionRank;
    return (activeSort.desc ? -1 : 1) * result || left.index - right.index;
  });
}

function splitUtteranceInput(input: string, existing: readonly string[]) {
  const known = new Set(
    existing.map((utterance) => utterance.trim().toLowerCase()),
  );
  const additions: string[] = [];
  const duplicates: string[] = [];
  for (const line of input.split(/\r?\n/)) {
    const utterance = line.trim();
    if (!utterance) continue;
    const key = utterance.toLowerCase();
    if (known.has(key)) duplicates.push(utterance);
    else {
      known.add(key);
      additions.push(utterance);
    }
  }
  return { additions, duplicates };
}

const SKIP_EDIT_WARNING_KEY = "studio:utterances:skip-edit-warning";

function escapeCsvCell(value: string) {
  return `"${value.replaceAll('"', '""')}"`;
}

export function EditUtterancesStep({
  isChecking,
  collisionError,
  onCheckCollisions,
  context,
  skillId,
  persistedUtterances,
  onUtteranceSaved,
  onUtterancesDeleted,
  onSaveBlockedChange,
  collisionMatches,
  isCollisionRevealRequested = false,
  onCollisionRevealHandled,
  onCollisionMatchesChange: setCollisionMatches,
  onCollisionCheckChange,
}: EditUtterancesStepProps) {
  const { user } = useAuthContext();
  const [input, setInput] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const inputSectionRef = useRef<HTMLDivElement>(null);
  const addErrorId = useId();
  const [rejectedUtteranceCount, setRejectedUtteranceCount] = useState(0);
  const [limitError, setLimitError] = useState<string>();
  const addError =
    limitError ??
    (rejectedUtteranceCount > 0
      ? editT.errors.duplicateUtterances(rejectedUtteranceCount)
      : undefined);
  const [selectedIds, setSelectedIds] = useState<Record<string, boolean>>({});
  const [displayedRowIds, setDisplayedRowIds] = useState<string[]>([]);
  const tableRef = useRef<HTMLDivElement>(null);
  const tableSortRef = useRef<DataGetDataType["sort"]>(undefined);
  const [pendingDeleteIds, setPendingDeleteIds] = useState<string[]>([]);
  const [utteranceNotice, setUtteranceNotice] = useState<{
    id: number;
    closeLabel: string;
    severity: "success" | "error";
    text: string;
  }>();
  const utteranceNoticeSequence = useRef(0);
  const utteranceNoticeRef = useRef<HTMLDivElement>(null);
  const [editingRowId, setEditingRowId] = useState<string>();
  const [editingValue, setEditingValue] = useState("");
  const [editError, setEditError] = useState<string>();
  const editErrorId = useId();
  const [isSavingUtterance, setIsSavingUtterance] = useState(false);
  const [isDeletingUtterances, setIsDeletingUtterances] = useState(false);
  const deleteInFlightRef = useRef(false);
  useEffect(() => {
    if (utteranceNotice && !isSavingUtterance && !isDeletingUtterances)
      utteranceNoticeRef.current?.focus();
  }, [utteranceNotice, isSavingUtterance, isDeletingUtterances]);
  const saveInFlightRef = useRef(false);
  const editorRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (editError && !isSavingUtterance) editorRef.current?.focus();
  }, [editError, isSavingUtterance]);
  const [pendingEditRow, setPendingEditRow] = useState<UtteranceRow | null>(
    null,
  );
  const [dontShowEditWarning, setDontShowEditWarning] = useState(false);
  const [skipEditWarning, setSkipEditWarning] = useState(() => {
    try {
      return window.sessionStorage.getItem(SKIP_EDIT_WARNING_KEY) === "true";
    } catch {
      return false;
    }
  });
  const [generationError, setGenerationError] = useState<string>();
  const { generateUtterances, isPending: isGenerating } =
    apiClient.skills.useGenerateUtterances();
  const generationInFlightRef = useRef(false);
  const canGenerate =
    Boolean(context.data.skillName.trim()) &&
    Boolean(context.data.description.trim());
  const isBusy = isSavingUtterance || isDeletingUtterances || isGenerating;
  const isSaveBlocked = Boolean(
    input.trim() ||
    editingRowId ||
    pendingEditRow ||
    pendingDeleteIds.length ||
    isBusy,
  );
  useEffect(() => {
    onSaveBlockedChange?.(isSaveBlocked);
  }, [isSaveBlocked, onSaveBlockedChange]);
  useEffect(() => () => onSaveBlockedChange?.(false), [onSaveBlockedChange]);
  const editingValueRef = useRef("");
  const utterances = context.data.utterances;
  const localUtteranceMetadata = context.data.localUtteranceMetadata;

  const rows = useMemo<UtteranceRow[]>(() => {
    const available = new Map<string, UtteranceResponse[]>();
    for (const persisted of persistedUtterances) {
      const key = persisted.utterance_text.trim();
      available.set(key, [...(available.get(key) ?? []), persisted]);
    }
    const assignedIds = new Set<string>();
    return utterances.map((utterance, index) => {
      const persisted = available.get(utterance.trim())?.shift();
      const sourceId =
        persisted?.utterance_id ??
        collisionMatches[utterance.trim().toLowerCase()]?.find(
          (match) =>
            match.utterance_text.trim() === utterance.trim() &&
            match.utterance_id &&
            !assignedIds.has(match.utterance_id),
        )?.utterance_id;
      if (sourceId) assignedIds.add(sourceId);
      const updatedAt =
        persisted?.updated_at ??
        localUtteranceMetadata?.[utterance.trim()]?.updated_at;
      return {
        createdBy: persisted
          ? persisted.created_by
          : localUtteranceMetadata?.[utterance.trim()]?.created_by,
        // Empty fallback, not a translated "N/A" string — UtteranceUpdaterCell already
        // renders "-" for an empty value, so there is no separate empty-state copy to add.
        lastModifiedOn: formatDate(updatedAt, ""),
        lastModifiedAt: getDateTime(updatedAt) ?? 0,
        collisionRank: Object.hasOwn(
          collisionMatches,
          utterance.trim().toLowerCase(),
        )
          ? Math.max(
              0,
              ...(collisionMatches[utterance.trim().toLowerCase()] ?? []).map(
                (match) => match.similarity,
              ),
            )
          : -1,
        id: `${index}-${utterance}`,
        index,
        utterance,
        utteranceId: sourceId ?? undefined,
      };
    });
  }, [
    utterances,
    persistedUtterances,
    collisionMatches,
    localUtteranceMetadata,
  ]);
  useBoundedUtteranceInput(inputRef, inputSectionRef, input);

  const {
    search,
    filters,
    handleFiltersChange,
    handleSearchChange,
    filteredRows,
    pageIndex,
    pageSize,
    onPaginationChange,
  } = useUtteranceTableControls(rows, collisionMatches);

  const highCollisionCount = rows.filter((row) =>
    (collisionMatches[row.utterance.trim().toLowerCase()] ?? []).some(
      (collision) => severityForSimilarity(collision.similarity) === "high",
    ),
  ).length;

  const selectedCount = Object.values(selectedIds).filter(Boolean).length;
  const isAllSelected =
    displayedRowIds.length > 0 &&
    displayedRowIds.every((id) => selectedIds[id]);
  const areRowActionsDisabled = isChecking || isAllSelected;

  const prependUtterances = useCallback(
    (additions: string[]) => {
      if (!additions.length) return;
      // One timestamp per call so a batch shares the same "last modified" time.
      const addedAt = new Date().toISOString();
      context.updateData((current) => ({
        ...current,
        utterances: [...additions, ...current.utterances],
        localUtteranceMetadata: {
          ...current.localUtteranceMetadata,
          ...Object.fromEntries(
            additions.map((utterance) => [
              utterance.trim(),
              { created_by: user?.email || null, updated_at: addedAt },
            ]),
          ),
        },
      }));
      // Row IDs include their index; keep selections and edits on the same utterance.
      const shiftedIds = new Map(
        rows.map((row) => [
          row.id,
          `${row.index + additions.length}-${row.utterance}`,
        ]),
      );
      setSelectedIds((current) =>
        Object.fromEntries(
          rows.flatMap((row) =>
            current[row.id] ? [[shiftedIds.get(row.id)!, true]] : [],
          ),
        ),
      );
      setEditingRowId((current) =>
        current ? shiftedIds.get(current) : undefined,
      );
      onPaginationChange({ pageIndex: 1, pageSize });
    },
    [context, onPaginationChange, pageSize, rows, user?.email],
  );

  const addUtterances = useCallback(() => {
    if (isChecking || generationInFlightRef.current) return;
    const { additions, duplicates } = splitUtteranceInput(input, utterances);
    if (utterances.length + additions.length > MAX_EXPERT_AGENT_UTTERANCES) {
      setLimitError(
        t.errors.utteranceLimitExceeded({
          adding: additions.length,
          current: utterances.length,
          limit: MAX_EXPERT_AGENT_UTTERANCES,
        }),
      );
      inputRef.current?.focus();
      return;
    }
    setLimitError(undefined);
    prependUtterances(additions);
    setInput(duplicates.join("\n"));
    setRejectedUtteranceCount(duplicates.length);
    if (duplicates.length) inputRef.current?.focus();
  }, [input, isChecking, prependUtterances, utterances]);

  const handleInputChange = useCallback(
    (event: ChangeEvent<HTMLTextAreaElement>) => {
      setInput(event.target.value);
      setRejectedUtteranceCount(0);
      setLimitError(undefined);
    },
    [],
  );

  const generate = useCallback(async () => {
    if (
      !canGenerate ||
      isChecking ||
      generationInFlightRef.current ||
      saveInFlightRef.current
    )
      return;
    if (utterances.length >= MAX_EXPERT_AGENT_UTTERANCES) {
      setGenerationError(t.errors.utteranceLimit(MAX_EXPERT_AGENT_UTTERANCES));
      return;
    }
    generationInFlightRef.current = true;
    setGenerationError(undefined);
    context.setStepLoading(true);
    try {
      const generated = await generateUtterances({
        existing_utterances: utterances,
        skill_description: context.data.description,
        skill_name: context.data.skillName,
      });
      const { additions } = splitUtteranceInput(
        generated.join("\n"),
        utterances,
      );
      if (utterances.length + additions.length > MAX_EXPERT_AGENT_UTTERANCES) {
        setGenerationError(
          t.errors.utteranceLimit(MAX_EXPERT_AGENT_UTTERANCES),
        );
        return;
      }
      if (!additions.length) {
        setGenerationError(t.errors.noUtterancesGenerated());
        return;
      }
      prependUtterances(additions);
    } catch {
      setGenerationError(t.errors.utteranceGeneration());
    } finally {
      generationInFlightRef.current = false;
      context.setStepLoading(false);
    }
  }, [
    canGenerate,
    context,
    generateUtterances,
    isChecking,
    prependUtterances,
    utterances,
  ]);
  const handleGenerateClick = useCallback(
    (event: MouseEvent<HTMLAnchorElement>) => {
      event.preventDefault();
      void generate();
    },
    [generate],
  );
  const dismissGenerationError = useCallback(
    () => setGenerationError(undefined),
    [],
  );

  const startEdit = useCallback((row: UtteranceRow) => {
    setEditError(undefined);
    setEditingRowId(row.id);
    setEditingValue(row.utterance);
    editingValueRef.current = row.utterance;
  }, []);

  const requestEdit = useCallback(
    (row: UtteranceRow) => {
      if (areRowActionsDisabled) return;
      if (skipEditWarning) {
        startEdit(row);
        return;
      }
      setDontShowEditWarning(false);
      setPendingEditRow(row);
    },
    [areRowActionsDisabled, skipEditWarning, startEdit],
  );

  const closeEditWarning = useCallback(() => {
    setPendingEditRow(null);
  }, []);

  const confirmEdit = useCallback(() => {
    if (areRowActionsDisabled || !pendingEditRow) return;
    const row = rows.find((item) => item.id === pendingEditRow.id);
    if (row) {
      if (dontShowEditWarning) {
        setSkipEditWarning(true);
        try {
          window.sessionStorage.setItem(SKIP_EDIT_WARNING_KEY, "true");
        } catch {
          // Keep the preference in memory when browser storage is unavailable.
        }
      }
      startEdit(row);
    }
    closeEditWarning();
  }, [
    areRowActionsDisabled,
    closeEditWarning,
    dontShowEditWarning,
    pendingEditRow,
    rows,
    startEdit,
  ]);

  const handleDontShowEditWarningChange = useCallback(
    (event: ChangeEvent<HTMLInputElement>) => {
      setDontShowEditWarning(event.target.checked);
    },
    [],
  );

  const cancelEdit = useCallback(() => {
    if (saveInFlightRef.current) return;
    setEditError(undefined);
    setEditingRowId(undefined);
    setEditingValue("");
    editingValueRef.current = "";
  }, []);

  const saveEdit = useCallback(async () => {
    if (isChecking || !editingRowId || saveInFlightRef.current) return;
    const value = editingValueRef.current.trim();
    if (!value) {
      setEditError(editT.errors.utteranceRequired());
      return;
    }
    const row = rows.find((item) => item.id === editingRowId);
    if (!row) return;
    const original = row.utterance;
    if (original === value) {
      cancelEdit();
      return;
    }
    saveInFlightRef.current = true;
    setUtteranceNotice(undefined);
    setEditError(undefined);
    setIsSavingUtterance(true);
    context.setStepLoading(true);
    try {
      const saved = row.utteranceId
        ? await apiClient.skills.updateUtterance({
            skillId,
            utteranceId: row.utteranceId,
            body: { utterance_text: value },
          })
        : undefined;
      const savedText = saved?.utterance_text ?? value;
      context.updateData((current) => {
        const metadata = { ...current.localUtteranceMetadata };
        const creator = metadata[original.trim()];
        delete metadata[original.trim()];
        // An edited draft is a new modification, so refresh its timestamp.
        if (!saved && creator) {
          metadata[savedText.trim()] = {
            ...creator,
            updated_at: new Date().toISOString(),
          };
        }
        return {
          ...current,
          utterances: current.utterances.map((utterance, index) =>
            `${index}-${utterance}` === editingRowId ? savedText : utterance,
          ),
          localUtteranceMetadata: metadata,
        };
      });
      if (saved) onUtteranceSaved(saved);
      const originalKey = original.trim().toLowerCase();
      const updatedKey = savedText.trim().toLowerCase();
      setCollisionMatches((current) => {
        const next = { ...current };
        delete next[originalKey];
        delete next[updatedKey];
        return next;
      });
      setSelectedIds((current) => {
        const next = { ...current };
        delete next[editingRowId];
        return next;
      });
      setEditingRowId(undefined);
      setEditingValue("");
      editingValueRef.current = "";
      setUtteranceNotice({
        id: ++utteranceNoticeSequence.current,
        closeLabel: t.actions.dismissNotice(),
        severity: "success",
        text: saved ? editT.update.success() : editT.update.draftSuccess(),
      });
    } catch (error) {
      setEditError(
        error instanceof StudioApiError
          ? error.detail
          : editT.errors.utteranceSave(),
      );
    } finally {
      saveInFlightRef.current = false;
      setIsSavingUtterance(false);
      context.setStepLoading(false);
    }
  }, [
    cancelEdit,
    context,
    editingRowId,
    isChecking,
    onUtteranceSaved,
    rows,
    setCollisionMatches,
    skillId,
  ]);

  const dismissUtteranceNotice = useCallback(
    () => setUtteranceNotice(undefined),
    [],
  );
  const closeDeleteDialog = useCallback(() => setPendingDeleteIds([]), []);
  const performDelete = useCallback(
    async (rowIds: readonly string[]) => {
      if (isChecking || !rowIds.length || deleteInFlightRef.current) return;
      deleteInFlightRef.current = true;
      setIsDeletingUtterances(true);
      context.setStepLoading(true);
      closeDeleteDialog();
      const selected = new Set(rowIds);
      const selectedRows = rows.filter((row) => selected.has(row.id));
      try {
        if (selectedRows.length !== selected.size) {
          throw new Error("Utterance selection changed");
        }
        const result = await deletePersistedUtterances(
          skillId,
          selectedRows.flatMap((row) =>
            row.utteranceId ? [row.utteranceId] : [],
          ),
        );
        const acknowledgedIds = new Set(result.acknowledgedIds);
        // On partial failure retain unacknowledged rows, including unsaved drafts.
        const deletedRows = result.success
          ? selectedRows
          : selectedRows.filter(
              (row) => row.utteranceId && acknowledgedIds.has(row.utteranceId),
            );
        const deletedUtterances = deletedRows.flatMap((row) =>
          row.utteranceId
            ? [{ utterance_id: row.utteranceId, utterance_text: row.utterance }]
            : [],
        );
        if (deletedRows.length) {
          const deletedIds = new Set(deletedRows.map((row) => row.id));
          const remainingRows = rows.filter((row) => !deletedIds.has(row.id));
          context.updateData((current) => ({
            ...current,
            utterances: remainingRows.map((row) => row.utterance),
            localUtteranceMetadata: Object.fromEntries(
              remainingRows.flatMap((row) => {
                const key = row.utterance.trim();
                const metadata = current.localUtteranceMetadata?.[key];
                return metadata ? [[key, metadata]] : [];
              }),
            ),
          }));
          if (deletedUtterances.length) onUtterancesDeleted(deletedUtterances);
          onCollisionCheckChange(false);
          setSelectedIds(
            Object.fromEntries(
              remainingRows.flatMap((row, index) =>
                selectedIds[row.id]
                  ? [[`${index}-${row.utterance}`, true]]
                  : [],
              ),
            ),
          );
          if (editingRowId) {
            const editedRowIndex = remainingRows.findIndex(
              (row) => row.id === editingRowId,
            );
            if (editedRowIndex < 0) cancelEdit();
            else
              setEditingRowId(
                `${editedRowIndex}-${remainingRows[editedRowIndex].utterance}`,
              );
          }
          const deletedKeys = new Set(
            deletedRows.map((row) => row.utterance.trim().toLowerCase()),
          );
          setCollisionMatches((current) =>
            Object.fromEntries(
              Object.entries(current).filter(([key]) => !deletedKeys.has(key)),
            ),
          );
        }
        if (!result.success && !deletedRows.length) throw result.error;
        setUtteranceNotice({
          id: ++utteranceNoticeSequence.current,
          closeLabel: editT.deletion.dismiss(),
          severity: result.success ? "success" : "error",
          text: result.success
            ? editT.deletion.success(deletedRows.length)
            : editT.deletion.partialFailure(deletedRows.length),
        });
      } catch (error) {
        setUtteranceNotice({
          id: ++utteranceNoticeSequence.current,
          closeLabel: editT.deletion.dismiss(),
          severity: "error",
          text:
            error instanceof StudioApiError
              ? error.detail
              : editT.deletion.error(),
        });
      } finally {
        deleteInFlightRef.current = false;
        setIsDeletingUtterances(false);
        context.setStepLoading(false);
      }
    },
    [
      cancelEdit,
      closeDeleteDialog,
      context,
      editingRowId,
      onCollisionCheckChange,
      isChecking,
      onUtterancesDeleted,
      rows,
      selectedIds,
      setCollisionMatches,
      skillId,
    ],
  );

  const requestDelete = useCallback(
    (rowIds: string[]) => {
      if (isChecking) return;
      if (!rowIds.length || deleteInFlightRef.current) return;
      setUtteranceNotice(undefined);
      const selected = new Set(rowIds);
      if (rows.some((row) => selected.has(row.id) && row.utteranceId)) {
        setPendingDeleteIds(rowIds);
      } else {
        void performDelete(rowIds);
      }
    },
    [isChecking, performDelete, rows],
  );

  const deleteRow = useCallback(
    (rowId: string) => {
      if (areRowActionsDisabled) return;
      requestDelete([rowId]);
    },
    [areRowActionsDisabled, requestDelete],
  );
  const deleteSelected = useCallback(() => {
    requestDelete(
      Object.entries(selectedIds)
        .filter(([, isSelected]) => isSelected)
        .map(([id]) => id),
    );
  }, [requestDelete, selectedIds]);
  const confirmDelete = useCallback(
    () => performDelete(pendingDeleteIds),
    [pendingDeleteIds, performDelete],
  );

  const checkCollisions = useCallback(async () => {
    if (
      isChecking ||
      isBusy ||
      generationInFlightRef.current ||
      saveInFlightRef.current ||
      deleteInFlightRef.current ||
      editingRowId ||
      pendingEditRow ||
      pendingDeleteIds.length
    )
      return;
    await onCheckCollisions(context.data);
  }, [
    context,
    editingRowId,
    isBusy,
    isChecking,
    onCheckCollisions,
    pendingEditRow,
    pendingDeleteIds.length,
  ]);

  const handleInputKeyDown = useCallback(
    (event: KeyboardEvent<HTMLTextAreaElement>) => {
      if (
        (event.shiftKey || event.metaKey || event.ctrlKey) &&
        event.key === "Enter"
      ) {
        event.preventDefault();
        addUtterances();
      }
    },
    [addUtterances],
  );

  const downloadCsv = useCallback(() => {
    const header = [
      editT.fields.utterance(),
      editT.fields.createdBy(),
      editT.fields.severity(),
      editT.table.similarity(),
      editT.table.collisionAgent(),
      editT.table.collisionUtterance(),
    ];
    const exportedSources = new Set<string>();
    const csvRows = rows.flatMap((row) => {
      const source = row.utterance.trim().toLowerCase();
      const collisions = collisionMatches[source] ?? [];
      if (!collisions.length) {
        return [[row.utterance, row.createdBy || "-", "", "", "", ""]];
      }
      if (exportedSources.has(source)) return [];
      exportedSources.add(source);
      return collisions.map((collision) => [
        row.utterance,
        row.createdBy || "-",
        severityForSimilarity(collision.similarity).toUpperCase(),
        `${Math.round(collision.similarity * 100)}%`,
        collision.matched_skill_name,
        collision.matched_utterance_text,
      ]);
    });
    const csv = [header, ...csvRows]
      .map((row) => row.map(escapeCsvCell).join(","))
      .join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = editT.utterances.fileName();
    link.click();
    URL.revokeObjectURL(url);
  }, [collisionMatches, rows]);

  const getTableData = useCallback(
    async ({
      page = 1,
      resultsPerPage = pageSize,
      sort: tableSort,
    }: DataGetDataType) => {
      tableSortRef.current = tableSort;
      const matchingRows = sortUtteranceRows(filteredRows, tableSort);
      const pageRows = matchingRows.slice(
        (page - 1) * resultsPerPage,
        page * resultsPerPage,
      );
      await Promise.resolve();
      setDisplayedRowIds((current) => {
        const next = pageRows.map((row) => row.id);
        return current.length === next.length &&
          current.every((id, index) => id === next[index])
          ? current
          : next;
      });
      return pageRows;
    },
    [filteredRows, pageSize],
  );

  // Odyssey's DataView keeps row expansion internal, so revealing a collision
  // opens its page, then toggles the row's own expand control once rendered.
  useEffect(() => {
    if (!isCollisionRevealRequested || isChecking) return;
    const sortedRows = sortUtteranceRows(filteredRows, tableSortRef.current);
    const targetPosition = sortedRows.reduce<number>((best, row, position) => {
      if (!collisionMatches[row.utterance.trim().toLowerCase()]?.length)
        return best;
      return best === -1 || row.collisionRank > sortedRows[best].collisionRank
        ? position
        : best;
    }, -1);
    if (targetPosition === -1) {
      onCollisionRevealHandled?.();
      return;
    }
    const target = sortedRows[targetPosition];
    const targetPage = Math.floor(targetPosition / pageSize) + 1;
    if (pageIndex !== targetPage) {
      onPaginationChange({ pageIndex: targetPage, pageSize });
      return;
    }
    if (!displayedRowIds.includes(target.id)) return;

    const frame = requestAnimationFrame(() => {
      const table = tableRef.current;
      // Match the inline editor too: it replaces the text while a row is edited.
      const utteranceCell = table
        ?.querySelector(
          `[data-testid="edit-utterances-text-${target.index}"], ` +
            `[data-testid="edit-utterances-inline-editor-${target.index}"]`,
        )
        ?.closest("td");
      const row = utteranceCell?.closest("tr");
      // The expand column renders immediately before the utterance column.
      const expandButton =
        utteranceCell?.previousElementSibling?.querySelector<HTMLButtonElement>(
          "button",
        );
      const isExpanded = Boolean(
        table?.querySelector(
          `[data-collision-details="${CSS.escape(target.id)}"]`,
        ),
      );
      if (expandButton && !isExpanded) expandButton.click();
      const prefersReducedMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)",
      ).matches;
      row?.scrollIntoView({
        behavior: prefersReducedMotion ? "auto" : "smooth",
        block: "center",
      });
      expandButton?.focus({ preventScroll: true });
      onCollisionRevealHandled?.();
    });
    return () => cancelAnimationFrame(frame);
  }, [
    collisionMatches,
    displayedRowIds,
    filteredRows,
    isChecking,
    isCollisionRevealRequested,
    onCollisionRevealHandled,
    onPaginationChange,
    pageIndex,
    pageSize,
  ]);

  const tableColumns = useMemo(
    () => [
      {
        accessorKey: "utterance",
        grow: true,
        header: editT.table.utterances(),
        Cell: ({ row }: { row: { original: UtteranceRow } }) => {
          const item = row.original;
          return editingRowId === item.id ? (
            <>
              <input
                ref={editorRef}
                aria-label={editT.utterances.ariaEdit(item.utterance)}
                aria-describedby={editError ? editErrorId : undefined}
                aria-invalid={Boolean(editError)}
                autoFocus
                data-testid={`edit-utterances-inline-editor-${item.index}`}
                onChange={(event) => {
                  setEditError(undefined);
                  setEditingValue(event.target.value);
                  editingValueRef.current = event.target.value;
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    void saveEdit();
                  }
                  if (event.key === "Escape") {
                    event.preventDefault();
                    cancelEdit();
                  }
                }}
                style={styles.inlineEditor as CSSProperties}
                value={editingValue}
              />
              {editError ? (
                <Box
                  component="p"
                  id={editErrorId}
                  role="alert"
                  sx={styles.inlineEditorError}
                >
                  {editError}
                </Box>
              ) : null}
            </>
          ) : (
            <Box
              data-testid={`edit-utterances-text-${item.index}`}
              onDoubleClick={() => requestEdit(item)}
              sx={styles.utteranceTooltipTrigger}
            >
              <PlainTextTooltip
                placement="bottom"
                text={item.utterance}
              >
                {item.utterance}
              </PlainTextTooltip>
            </Box>
          );
        },
      },
      {
        accessorKey: "lastModifiedAt",
        grow: true,
        header: editT.table.lastModifiedOn(),
        Cell: ({ row }: { row: { original: UtteranceRow } }) =>
          editingRowId === row.original.id ? null : (
            <UtteranceUpdaterCell value={row.original.lastModifiedOn} />
          ),
      },
      {
        accessorKey: "collisionRank",
        grow: true,
        header: editT.table.collision(),
        muiTableBodyCellProps: { align: "center" },
        muiTableHeadCellProps: { align: "center" },
        Cell: ({ row }: { row: { original: UtteranceRow } }) => {
          if (editingRowId === row.original.id) return null;
          const key = row.original.utterance.trim().toLowerCase();
          const collisions = collisionMatches[key] ?? [];
          const severity = getRowSeverity(collisions);
          return (
            <Box sx={styles.centeredCollisionCell}>
              {severity ? (
                <Status
                  label={`${EDIT_SEVERITY_LABEL[severity]()}: ${getHighestSimilarity(collisions)}%`}
                  severity={SEVERITY_BADGE_COLOR[severity]}
                  variant="pill"
                />
              ) : Object.hasOwn(collisionMatches, key) ? (
                <Status
                  label={editT.collision.noneFound()}
                  severity="default"
                  variant="pill"
                />
              ) : (
                editT.collision.unchecked()
              )}
            </Box>
          );
        },
      },
    ],
    [
      editingRowId,
      editError,
      editingValue,
      saveEdit,
      cancelEdit,
      requestEdit,
      collisionMatches,
      editErrorId,
    ],
  );

  const renderTableActions = useCallback(
    (row?: UtteranceRow) => {
      return (
        <>
          {row && editingRowId === row.id ? (
            <>
              <Button
                ariaLabel={editT.actions.save()}
                isDisabled={isChecking}
                label=""
                onClick={() => void saveEdit()}
                size="small"
                startIcon={<CheckIcon />}
                tooltipText={editT.actions.save()}
                variant="primary"
              />
              <Button
                ariaLabel={editT.actions.cancel()}
                label=""
                onClick={cancelEdit}
                size="small"
                startIcon={<CloseIcon />}
                tooltipText={editT.actions.cancel()}
                variant="secondary"
              />
            </>
          ) : (
            <>
              <Button
                ariaLabel={editT.actions.edit()}
                isDisabled={!row || areRowActionsDisabled}
                label=""
                onClick={() => row && requestEdit(row)}
                size="small"
                startIcon={<EditIcon />}
                tooltipText={editT.actions.edit()}
                variant="floating"
              />
              <Button
                ariaLabel={editT.actions.delete()}
                isDisabled={!row || areRowActionsDisabled}
                label=""
                onClick={() => row && deleteRow(row.id)}
                size="small"
                startIcon={<DeleteIcon />}
                tooltipText={editT.actions.delete()}
                variant="floating"
              />
            </>
          )}
        </>
      );
    },
    [
      editingRowId,
      isChecking,
      areRowActionsDisabled,
      saveEdit,
      cancelEdit,
      requestEdit,
      deleteRow,
    ],
  );

  return (
    <Box
      data-testid="edit-expert-agent-utterances-step"
      sx={styles.root}
    >
      <Box sx={styles.tableContainer}>
        <div
          aria-busy={isBusy}
          inert={isBusy}
        >
          <Box sx={styles.description}>
            <p className="lite-paragraph">{editT.utterances.description()}</p>
          </Box>

          <Box
            ref={inputSectionRef}
            sx={styles.intro}
          >
            <Box
              data-testid="edit-utterances-add-row"
              sx={styles.addRow}
            >
              <Box sx={styles.addField}>
                <textarea
                  aria-describedby={addError ? addErrorId : undefined}
                  aria-invalid={Boolean(addError)}
                  aria-label={t.fields.addUtterances()}
                  data-testid="edit-utterances-input"
                  id="edit-set-utterances-input"
                  onChange={handleInputChange}
                  onKeyDown={handleInputKeyDown}
                  placeholder={t.placeholders.utterances()}
                  ref={inputRef}
                  style={styles.addInput as CSSProperties}
                  value={input}
                  readOnly={isChecking}
                />
                {addError && (
                  <Box
                    component="p"
                    id={addErrorId}
                    role="alert"
                    sx={styles.inlineEditorError}
                  >
                    {addError}
                  </Box>
                )}
              </Box>
              <span data-testid="edit-utterances-add-button">
                <Button
                  isDisabled={isChecking || !input.trim()}
                  label={editT.actions.add()}
                  onClick={addUtterances}
                  variant="secondary"
                />
              </span>
            </Box>
            <Box
              data-testid="edit-utterances-generate-row"
              sx={styles.generateRow}
            >
              {canGenerate && !isBusy && !isChecking ? (
                <Link
                  href="#generate-utterances"
                  icon={<GenerateWithAiIcon />}
                  onClick={handleGenerateClick}
                >
                  {t.actions.generateWithAi()}
                </Link>
              ) : (
                <Box
                  component="span"
                  sx={styles.disabledGenerateLink}
                >
                  <GenerateWithAiIcon />
                  {isGenerating
                    ? t.actions.generating()
                    : t.actions.generateWithAi()}
                </Box>
              )}
              <span data-testid="generate-with-ai-tooltip">
                <IconWithTooltip
                  placement="top"
                  tooltipText={t.hints.utteranceInfo()}
                />
              </span>
            </Box>
          </Box>

          <Box sx={styles.collisionNotice}>
            {generationError ? (
              <DismissibleCallout
                closeLabel={t.actions.dismissNotice()}
                onClose={dismissGenerationError}
                role="alert"
                severity="error"
                text={generationError}
                title={t.errors.utteranceGenerationTitle()}
              />
            ) : null}
            {isChecking || collisionError ? (
              <DismissibleCallout
                role={isChecking ? "status" : "alert"}
                severity={isChecking ? "info" : "error"}
                text={
                  isChecking ? editT.collision.checkingStep() : collisionError
                }
              />
            ) : highCollisionCount ? (
              <DismissibleCallout
                testId="edit-utterances-high-collision-notice"
                role="alert"
                severity="error"
                text={editT.collision.postCheckHighCollisionNotice(
                  highCollisionCount,
                )}
              />
            ) : (
              <DismissibleCallout
                testId="edit-utterances-collision-notice"
                role="status"
                severity="info"
                text={editT.collision.info()}
              />
            )}
            {utteranceNotice ? (
              <div
                ref={utteranceNoticeRef}
                tabIndex={-1}
                role="region"
                aria-label={utteranceNotice.text}
              >
                <DismissibleCallout
                  key={utteranceNotice.id}
                  closeLabel={utteranceNotice.closeLabel}
                  onClose={dismissUtteranceNotice}
                  role={
                    utteranceNotice.severity === "error" ? "alert" : "status"
                  }
                  severity={utteranceNotice.severity}
                  text={utteranceNotice.text}
                />
              </div>
            ) : null}
          </Box>

          <Box sx={styles.intro}>
            <Box sx={styles.listHeader}>
              <Heading4>{editT.utterances.title(utterances.length)}</Heading4>
              <Box sx={styles.count}>
                {selectedCount ? editT.table.selected(selectedCount) : null}
              </Box>
            </Box>
            <Box data-testid="edit-utterances-filters">
              <DataFilters
                additionalActions={
                  <Box sx={styles.toolbarActions}>
                    <span data-testid="edit-utterances-check-collisions">
                      <Button
                        isDisabled={
                          isChecking ||
                          isBusy ||
                          Boolean(
                            editingRowId ||
                            pendingEditRow ||
                            pendingDeleteIds.length,
                          )
                        }
                        label={
                          isChecking
                            ? editT.actions.checking()
                            : editT.actions.checkCollisions()
                        }
                        onClick={checkCollisions}
                        variant="secondary"
                      />
                    </span>
                    {selectedCount > 0 ? (
                      <span data-testid="edit-utterances-delete-selected">
                        <Button
                          ariaLabel={editT.actions.deleteSelectedUtterances()}
                          isDisabled={isChecking}
                          label=""
                          onClick={deleteSelected}
                          startIcon={<DeleteIcon />}
                          tooltipText={editT.actions.deleteSelectedUtterances()}
                          variant="secondary"
                        />
                      </span>
                    ) : null}
                    <span data-testid="edit-utterances-download-csv">
                      <Button
                        ariaLabel={editT.actions.downloadUtterancesCsv()}
                        label=""
                        onClick={downloadCsv}
                        startIcon={<DownloadIcon />}
                        tooltipText={editT.actions.downloadUtterancesCsv()}
                        variant="secondary"
                      />
                    </span>
                  </Box>
                }
                defaultSearchTerm={search}
                filters={filters}
                onChangeFilters={handleFiltersChange}
                onChangeSearch={handleSearchChange}
                searchFieldLabel={editT.table.searchUtterances()}
              />
            </Box>

            <Box
              data-testid="edit-utterances-table"
              ref={tableRef}
              sx={styles.dataViewTable}
            >
              <ListingDataViewTable<UtteranceRow>
                currentPage={pageIndex}
                getData={getTableData}
                getRowId={(row) => row.id}
                hasPagination
                hasRowSelection
                isLoading={isChecking}
                onPaginationChange={onPaginationChange}
                onRowSelectionChange={setSelectedIds}
                resultsPerPage={pageSize}
                rowSelection={selectedIds}
                tableLayoutOptions={{
                  columns: tableColumns,
                  hasSorting: true,
                  rowActionButtons: renderTableActions,
                  renderDetailPanel: ({ row }) => {
                    const collisions =
                      collisionMatches[
                        row.original.utterance.trim().toLowerCase()
                      ] ?? [];
                    return collisions.length ? (
                      <>
                        {row.getIsExpanded() ? (
                          <div data-collision-details={row.id}>
                            <UtteranceCollisionDetails
                              collisions={collisions}
                            />
                          </div>
                        ) : null}
                      </>
                    ) : null;
                  },
                }}
                totalRows={filteredRows.length}
              />
            </Box>
          </Box>
        </div>
        {isGenerating ? (
          <Box sx={styles.tableOverlay}>
            <LoadingSpinner label={t.actions.generating()} />
          </Box>
        ) : null}
      </Box>
      <Modal
        disableEscapeKeyDown
        hideBackdrop
        open={isSavingUtterance || isDeletingUtterances}
        sx={styles.pageLoader}
      >
        <div tabIndex={-1}>
          <LoadingSpinner
            label={
              isDeletingUtterances
                ? editT.loading.deletingUtterances()
                : isSavingUtterance
                  ? editT.loading.savingUtterance()
                  : editT.loading.checkingCollisions()
            }
          />
        </div>
      </Modal>
      {pendingDeleteIds.length > 0 && (
        <Dialog
          isOpen
          onClose={closeDeleteDialog}
          title={editT.deletion.title(pendingDeleteIds.length)}
          primaryCallToActionComponent={
            <Button
              label={editT.deletion.confirm(pendingDeleteIds.length)}
              onClick={confirmDelete}
              variant="danger"
            />
          }
          secondaryCallToActionComponent={
            <Button
              label={editT.actions.cancel()}
              onClick={closeDeleteDialog}
              variant="secondary"
            />
          }
        >
          <Box sx={styles.deletionDialogContent}>
            <Paragraph>
              {editT.deletion.summary(pendingDeleteIds.length)}
            </Paragraph>
          </Box>
        </Dialog>
      )}
      <Dialog
        isOpen={pendingEditRow !== null}
        onClose={closeEditWarning}
        title={editT.editWarning.title()}
        primaryCallToActionComponent={
          <Button
            label={editT.editWarning.confirm()}
            onClick={confirmEdit}
            variant="primary"
          />
        }
        secondaryCallToActionComponent={
          <Button
            label={editT.actions.cancel()}
            onClick={closeEditWarning}
            variant="secondary"
          />
        }
      >
        <Box sx={styles.editWarningContent}>
          <Box sx={styles.mutedText}>
            <Paragraph>{editT.editWarning.description()}</Paragraph>
          </Box>
          <Checkbox
            isChecked={dontShowEditWarning}
            label={editT.editWarning.dontShowAgain()}
            onChange={handleDontShowEditWarningChange}
          />
        </Box>
      </Dialog>
    </Box>
  );
}
