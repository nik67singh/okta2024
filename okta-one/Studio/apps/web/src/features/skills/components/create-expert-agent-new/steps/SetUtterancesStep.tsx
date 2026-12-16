import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type CSSProperties,
  type KeyboardEvent,
  type MouseEvent,
} from "react";
import { Box, Button, IconWithTooltip, Link } from "@okta/odyssey-react-mui";
import { DataView, type DataGetDataType } from "@okta/odyssey-react-mui/labs";
import {
  CheckIcon,
  CloseIcon,
  DeleteIcon,
  EditIcon,
} from "@okta/odyssey-react-mui/icons";
import { DismissibleCallout } from "@/components/common/feedback";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { apiClient } from "@/lib/apiClient";
import {
  DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE,
  MAX_EXPERT_AGENT_UTTERANCES,
} from "../constants";
import { createExpertAgentNewTranslations as t } from "../translations";
import type { ExpertAgentDraft, RowSelectionState } from "../types";
import { setUtterancesStepStyles as styles } from "./SetUtterancesStep.styles";
import { useUtterancePagination } from "../../use-utterance-pagination";
import { GenerateWithAiIcon } from "../../GenerateWithAiIcon";
import { useBoundedUtteranceInput } from "../../use-bounded-utterance-input";

type SetUtterancesStepProps = {
  context: WorkflowStepContext<ExpertAgentDraft>;
};

type UtteranceRow = {
  id: string;
  utterance: string;
};

type InlineUtteranceEditorProps = {
  existingUtterances: readonly string[];
  initialValue: string;
  onCancel: () => void;
  onDraftChange: (value: string) => void;
  onSave: (value: string) => void;
  rowId: string;
};

function InlineUtteranceEditor({
  existingUtterances,
  initialValue,
  onCancel,
  onDraftChange,
  onSave,
  rowId,
}: InlineUtteranceEditorProps) {
  const [value, setValue] = useState(initialValue);
  const normalizedValue = value.trim().toLowerCase();
  const hasDuplicate = existingUtterances.some(
    (utterance, index) =>
      `${index}-${utterance}` !== rowId &&
      Boolean(normalizedValue) &&
      utterance.trim().toLowerCase() === normalizedValue,
  );

  useEffect(() => {
    setValue(initialValue);
  }, [initialValue]);

  return (
    <Box sx={styles.inlineEditor}>
      <input
        aria-invalid={hasDuplicate || undefined}
        aria-label={t.actions.editUtterance(initialValue)}
        autoFocus
        onChange={(event: ChangeEvent<HTMLInputElement>) => {
          setValue(event.target.value);
          onDraftChange(event.target.value);
        }}
        onKeyDown={(event: KeyboardEvent<HTMLInputElement>) => {
          if (event.key === "Enter") {
            event.preventDefault();
            onSave(value);
          } else if (event.key === "Escape") {
            event.preventDefault();
            onCancel();
          }
        }}
        style={styles.inlineEditorInput as CSSProperties}
        value={value}
      />
      {hasDuplicate ? (
        <span
          role="alert"
          style={styles.inlineEditorError as CSSProperties}
        >
          {t.errors.duplicateUtterance()}
        </span>
      ) : null}
    </Box>
  );
}

function uniqueUtterances(input: string, existing: readonly string[]) {
  const known = new Set(
    existing.map((utterance) => utterance.trim().toLowerCase()),
  );
  return input
    .split(/\r?\n/)
    .map((utterance) => utterance.trim())
    .filter(
      (utterance) =>
        Boolean(utterance) &&
        !known.has(utterance.toLowerCase()) &&
        known.add(utterance.toLowerCase()),
    );
}

export function SetUtterancesStep({ context }: SetUtterancesStepProps) {
  const [input, setInput] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const inputSectionRef = useRef<HTMLDivElement>(null);
  const [editingRowId, setEditingRowId] = useState<string>();
  const [editingValue, setEditingValue] = useState("");
  const editingValueRef = useRef("");
  const [generationError, setGenerationError] = useState<string>();
  const [limitError, setLimitError] = useState<string>();
  const [deletionSuccessCount, setDeletionSuccessCount] = useState<number>();
  const [filteredRowsCount, setFilteredRowsCount] = useState(0);
  const { pageIndex, pageSize, onPaginationChange } = useUtterancePagination(
    filteredRowsCount,
    DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE,
  );
  const [selectedUtteranceIds, setSelectedUtteranceIds] =
    useState<RowSelectionState>({});
  const { generateUtterances, isPending } =
    apiClient.skills.useGenerateUtterances();
  const utterances = context.data.utterances;
  const canGenerate =
    Boolean(context.data.skillName.trim()) &&
    Boolean(context.data.description.trim());
  useBoundedUtteranceInput(inputRef, inputSectionRef, input);

  const utteranceRows = useMemo<UtteranceRow[]>(
    () =>
      utterances.map((utterance, index) => ({
        id: `${index}-${utterance}`,
        utterance,
      })),
    [utterances],
  );
  const isAllUtterancesSelected = useMemo(
    () =>
      utteranceRows.length > 0 &&
      utteranceRows.every((row) => selectedUtteranceIds[row.id]),
    [selectedUtteranceIds, utteranceRows],
  );

  const getData = useCallback(
    async ({
      page = 1,
      resultsPerPage = DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE,
      search,
      sort,
    }: DataGetDataType) => {
      const normalizedSearch = search?.trim().toLowerCase() ?? "";
      const matchingRows = normalizedSearch
        ? utteranceRows.filter((row) =>
            row.utterance.toLowerCase().includes(normalizedSearch),
          )
        : utteranceRows;
      const sortedRows = [...matchingRows];
      const activeSort = sort?.[0];

      if (activeSort?.id === "utterance") {
        sortedRows.sort((first, second) => {
          const result = first.utterance.localeCompare(second.utterance);
          return activeSort.desc ? -result : result;
        });
      }

      // DataView accepts async sources; defer this derived count until after its render.
      await Promise.resolve();
      setFilteredRowsCount((currentCount) =>
        currentCount === sortedRows.length ? currentCount : sortedRows.length,
      );
      const lastPage = Math.max(
        1,
        Math.ceil(sortedRows.length / resultsPerPage),
      );
      const start = (Math.min(page, lastPage) - 1) * resultsPerPage;

      return sortedRows.slice(start, start + resultsPerPage);
    },
    [utteranceRows],
  );

  const hasDuplicateEdit = useCallback(
    (rowId: string, value = editingValue) => {
      const normalizedValue = value.trim().toLowerCase();
      if (!normalizedValue) return false;

      return utterances.some(
        (utterance, index) =>
          `${index}-${utterance}` !== rowId &&
          utterance.trim().toLowerCase() === normalizedValue,
      );
    },
    [editingValue, utterances],
  );

  const saveEdit = useCallback(
    (value = editingValueRef.current) => {
      const updatedUtterance = value.trim();
      if (
        !editingRowId ||
        !updatedUtterance ||
        hasDuplicateEdit(editingRowId, value)
      ) {
        return;
      }

      context.updateData({
        utterances: utterances.map((utterance, index) =>
          `${index}-${utterance}` === editingRowId
            ? updatedUtterance
            : utterance,
        ),
      });
      setEditingRowId(undefined);
      setEditingValue("");
    },
    [context, editingRowId, hasDuplicateEdit, utterances],
  );

  const cancelEdit = useCallback(() => {
    setEditingRowId(undefined);
    setEditingValue("");
    editingValueRef.current = "";
  }, []);

  const startEditing = useCallback((row: UtteranceRow) => {
    setEditingRowId(row.id);
    setEditingValue(row.utterance);
    editingValueRef.current = row.utterance;
  }, []);

  const handleEditDraftChange = useCallback((value: string) => {
    editingValueRef.current = value;
  }, []);

  const renderUtteranceCell = useCallback(
    ({ row }: { row: { original: UtteranceRow } }) =>
      row.original.id === editingRowId ? (
        <InlineUtteranceEditor
          existingUtterances={utterances}
          initialValue={row.original.utterance}
          onCancel={cancelEdit}
          onDraftChange={handleEditDraftChange}
          onSave={saveEdit}
          rowId={row.original.id}
        />
      ) : (
        <div
          onDoubleClick={() => startEditing(row.original)}
          style={styles.utteranceText as CSSProperties}
        >
          {row.original.utterance}
        </div>
      ),
    [
      cancelEdit,
      editingRowId,
      handleEditDraftChange,
      saveEdit,
      startEditing,
      utterances,
    ],
  );

  const columns = useMemo(
    () => [
      {
        Cell: renderUtteranceCell,
        accessorKey: "utterance",
        enableColumnActions: false,
        enableColumnFilter: false,
        enableHiding: false,
        enableSorting: true,
        header: t.table.utterance(),
        id: "utterance",
        minSize: 600,
        size: 760,
      },
    ],
    [renderUtteranceCell],
  );

  const addUtterances = useCallback(() => {
    if (isPending) return;
    const additions = uniqueUtterances(input, utterances);
    if (!additions.length) return;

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
    context.updateData({ utterances: [...utterances, ...additions] });
    setInput("");
  }, [context, input, isPending, utterances]);

  const deleteSelectedUtterances = useCallback(() => {
    const selectedIds = new Set(
      Object.entries(selectedUtteranceIds)
        .filter(([, selected]) => selected)
        .map(([id]) => id),
    );
    if (!selectedIds.size) return;
    setDeletionSuccessCount(selectedIds.size);

    context.updateData({
      utterances: utterances.filter(
        (_, index) => !selectedIds.has(`${index}-${utterances[index]}`),
      ),
    });
    if (editingRowId && selectedIds.has(editingRowId)) {
      setEditingRowId(undefined);
      setEditingValue("");
    }
    setSelectedUtteranceIds({});
  }, [context, editingRowId, selectedUtteranceIds, utterances]);

  const generate = useCallback(async () => {
    setGenerationError(undefined);
    if (utterances.length >= MAX_EXPERT_AGENT_UTTERANCES) {
      setGenerationError(t.errors.utteranceLimit(MAX_EXPERT_AGENT_UTTERANCES));
      return;
    }
    try {
      const generated = await generateUtterances({
        existing_utterances: utterances,
        skill_description: context.data.description,
        skill_name: context.data.skillName,
      });
      const additions = uniqueUtterances(generated.join("\n"), utterances);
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
      context.updateData({ utterances: [...utterances, ...additions] });
    } catch {
      setGenerationError(t.errors.utteranceGeneration());
    }
  }, [context, generateUtterances, utterances]);

  const handleInputChange = useCallback(
    (event: ChangeEvent<HTMLTextAreaElement>) => {
      setInput(event.target.value);
      setLimitError(undefined);
    },
    [],
  );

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

  const handleGenerateClick = useCallback(
    (event: MouseEvent<HTMLAnchorElement>) => {
      event.preventDefault();
      if (!isPending) void generate();
    },
    [generate, isPending],
  );

  const dismissDeletionSuccess = useCallback(
    () => setDeletionSuccessCount(undefined),
    [],
  );
  const dismissGenerationError = useCallback(
    () => setGenerationError(undefined),
    [],
  );
  const dismissLimitError = useCallback(() => setLimitError(undefined), []);

  const removeUtterance = useCallback(
    (rowId: string) => {
      context.updateData({
        utterances: utterances.filter(
          (_, index) => `${index}-${utterances[index]}` !== rowId,
        ),
      });
    },
    [context, utterances],
  );

  const handleRowSelectionChange = useCallback(
    (selection: RowSelectionState) => {
      setSelectedUtteranceIds(selection);
    },
    [],
  );

  const renderRowActions = useCallback(
    (row?: UtteranceRow) => {
      if (!row) return <></>;

      return (
        <Box sx={styles.rowActions}>
          {editingRowId === row.id ? (
            <>
              <Button
                ariaLabel={t.actions.saveEdit()}
                isDisabled={!editingValue.trim() || hasDuplicateEdit(row.id)}
                label=""
                onClick={() => saveEdit()}
                size="small"
                startIcon={<CheckIcon />}
                tooltipText={t.actions.saveEdit()}
                variant="primary"
              />
              <Button
                ariaLabel={t.actions.cancelEdit()}
                label=""
                onClick={cancelEdit}
                size="small"
                startIcon={<CloseIcon />}
                tooltipText={t.actions.cancelEdit()}
                variant="secondary"
              />
            </>
          ) : (
            <Button
              ariaLabel={t.actions.editUtterance(row.utterance)}
              isDisabled={isAllUtterancesSelected}
              label=""
              onClick={() => startEditing(row)}
              size="small"
              startIcon={<EditIcon />}
              tooltipText={t.actions.edit()}
              variant="floating"
            />
          )}
          {editingRowId !== row.id ? (
            <Button
              ariaLabel={t.actions.removeUtterance(row.utterance)}
              isDisabled={isAllUtterancesSelected}
              label=""
              onClick={() => removeUtterance(row.id)}
              size="small"
              startIcon={<DeleteIcon />}
              tooltipText={t.actions.remove()}
              variant="floating"
            />
          ) : null}
        </Box>
      );
    },
    [
      cancelEdit,
      editingRowId,
      editingValue,
      hasDuplicateEdit,
      isAllUtterancesSelected,
      removeUtterance,
      saveEdit,
      startEditing,
    ],
  );

  const tableLayoutOptions = useMemo(
    () => ({
      columns,
      hasColumnResizing: true,
      hasSorting: true,
      rowActionButtons: renderRowActions,
    }),
    [columns, renderRowActions],
  );

  return (
    <Box
      aria-busy={isPending}
      data-testid="set-utterances-step"
      sx={styles.root}
    >
      <p className="lite-paragraph">{t.steps.utterancesDescription()}</p>
      <Box sx={styles.generationFrame}>
        {isPending ? (
          <Box
            aria-label={t.actions.generating()}
            data-testid="set-utterances-loading"
            role="status"
            sx={styles.generationOverlay}
          >
            <LoadingSpinner label={t.actions.generating()} />
          </Box>
        ) : null}
        <Box
          ref={inputSectionRef}
          sx={styles.inputSection}
        >
          <Box sx={styles.inputRow}>
            <Box sx={styles.inputField}>
              <textarea
                ref={inputRef}
                aria-invalid={Boolean(limitError)}
                aria-describedby={
                  limitError ? "set-utterances-input-error" : undefined
                }
                aria-label={t.fields.addUtterances()}
                id="set-utterances-input"
                onChange={handleInputChange}
                onKeyDown={handleInputKeyDown}
                placeholder={t.placeholders.utterances()}
                style={styles.utteranceInput as CSSProperties}
                value={input}
              />
            </Box>
            <Button
              isDisabled={!input.trim() || isPending}
              label={t.actions.add()}
              onClick={addUtterances}
              variant="secondary"
            />
          </Box>
          <Box sx={styles.actions}>
            {canGenerate && !isPending ? (
              <Link
                href="#generate-utterances"
                icon={<GenerateWithAiIcon />}
                onClick={handleGenerateClick}
              >
                {isPending
                  ? t.actions.generating()
                  : t.actions.generateWithAi()}
              </Link>
            ) : (
              <Box
                aria-disabled="true"
                component="span"
                sx={styles.disabledGenerateLink}
              >
                <GenerateWithAiIcon />
                {isPending
                  ? t.actions.generating()
                  : t.actions.generateWithAi()}
              </Box>
            )}
            <IconWithTooltip
              placement="top"
              testId="generate-with-ai-tooltip"
              tooltipText={t.hints.utteranceInfo()}
            />
          </Box>
          {limitError ? (
            <Box
              id="set-utterances-input-error"
              sx={styles.inputError}
            >
              <DismissibleCallout
                closeLabel={t.actions.dismissNotice()}
                onClose={dismissLimitError}
                role="alert"
                severity="error"
                text={limitError}
                title={t.errors.utteranceLimitExceededTitle()}
              />
            </Box>
          ) : null}
        </Box>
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
        <Box sx={styles.utteranceList}>
          <Box
            component="h3"
            sx={styles.utteranceListHeading}
          >
            {`Utterances (${utterances.length})`}
          </Box>
          {deletionSuccessCount ? (
            <DismissibleCallout
              closeLabel={t.actions.dismissDeletionSuccess()}
              onClose={dismissDeletionSuccess}
              role="status"
              severity="success"
              text={t.actions.deletedUtterances(deletionSuccessCount)}
            />
          ) : null}
          <Box sx={styles.tableFrame}>
            {utterances.length ? (
              <DataView<UtteranceRow>
                availableLayouts={["table"]}
                currentPage={pageIndex}
                additionalActionButton={
                  <Button
                    ariaLabel={t.actions.deleteSelectedUtterances()}
                    isDisabled={
                      !Object.values(selectedUtteranceIds).some(Boolean)
                    }
                    label=""
                    onClick={deleteSelectedUtterances}
                    startIcon={<DeleteIcon />}
                    tooltipText={t.actions.deleteSelectedUtterances()}
                    variant="secondary"
                  />
                }
                getData={getData}
                getRowId={(row) => row.id}
                hasPagination
                hasRowSelection
                hasSearch
                initialLayout="table"
                isEmpty={false}
                onRowSelectionChange={handleRowSelectionChange}
                onPaginationChange={onPaginationChange}
                resultsPerPage={pageSize}
                rowSelection={selectedUtteranceIds}
                searchFieldLabel={t.table.search()}
                tableLayoutOptions={tableLayoutOptions}
                totalRows={filteredRowsCount}
              />
            ) : (
              <Box sx={styles.emptyState}>
                <Box
                  component="p"
                  sx={styles.emptyStateTitle}
                >
                  {t.empty.utterancesTitle()}
                </Box>
                <Box
                  component="p"
                  sx={styles.emptyStateDescription}
                >
                  {t.empty.utterancesDescription()}
                </Box>
              </Box>
            )}
          </Box>
        </Box>
      </Box>
    </Box>
  );
}
