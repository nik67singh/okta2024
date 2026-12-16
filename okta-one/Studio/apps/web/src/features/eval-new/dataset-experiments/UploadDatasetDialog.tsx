"use client";

import { DismissibleCallout } from "@/components/common/feedback";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import {
  Box,
  Button,
  CircularProgress,
  Dialog,
  FileUploader,
  type FocusHandle,
  Stack,
  TextField,
} from "@okta/odyssey-react-mui";
import Tooltip from "@mui/material/Tooltip";
import {
  DownloadIcon,
  InformationCircleIcon,
} from "@okta/odyssey-react-mui/icons";
import type { UploadedDataset } from "@/lib/apiClient";
import { translate as t } from "@/locales/translator";
import { MAX_DATASET_BYTES } from "./upload-constants";
import type { FileValidation } from "./upload-validation";
import { validateFile } from "./validate-file";
import { useDatasetUpload } from "./useDatasetUpload";
import { uploadStyles } from "./datasets.styles";
import styles from "./UploadDatasetDialog.module.css";

export function UploadDatasetDialog({
  canUpload,
  onClose,
  onUploaded,
}: {
  canUpload: boolean;
  onClose: () => void;
  onUploaded: (dataset: UploadedDataset) => void;
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState<File>();
  const [validation, setValidation] = useState<FileValidation>();
  const [isValidating, setValidating] = useState(false);
  const stopValidation = useRef<(() => void) | undefined>(undefined);
  const validationId = useRef(0);
  const uploaderRef = useRef<HTMLDivElement>(null);
  const replacementInputRef = useRef<HTMLInputElement>(null);
  const replaceButtonRef = useRef<FocusHandle>({ focus: () => undefined });
  const restorePickerFocus = useRef(false);
  const fileId = useId();
  const upload = useDatasetUpload(onUploaded);
  const focusName = useCallback(
    (node: HTMLDivElement | null) => node?.querySelector("input")?.focus(),
    [],
  );
  useEffect(
    () => () => {
      validationId.current++;
      stopValidation.current?.();
    },
    [],
  );
  useEffect(() => {
    if (file) {
      replaceButtonRef.current?.focus();
    } else if (restorePickerFocus.current) {
      restorePickerFocus.current = false;
      uploaderRef.current
        ?.querySelector<HTMLInputElement>('input[type="file"]')
        ?.focus();
    }
  }, [file]);

  const select = (files: File[]) => {
    if (upload.isBusy) return;
    if (!files.length) {
      restorePickerFocus.current = true;
      stopValidation.current?.();
      validationId.current++;
      setFile(undefined);
      setValidation(undefined);
      setValidating(false);
      if (!nameError) upload.reset();
      return;
    }
    stopValidation.current?.();
    const id = ++validationId.current;
    const next = files[0];
    setFile(next);
    setValidation(undefined);
    if (!nameError) upload.reset();
    const code =
      files.length > 1
        ? "INVALID_FILE_COUNT"
        : !next.name.toLowerCase().endsWith(".csv")
          ? "INVALID_FILE_TYPE"
          : next.size > MAX_DATASET_BYTES
            ? "FILE_TOO_LARGE"
            : undefined;
    if (code) {
      setValidation({ count: 0, code });
      setValidating(false);
      return;
    }
    setValidating(true);
    try {
      stopValidation.current = validateFile(next, (result) => {
        if (validationId.current !== id) return;
        setValidation(result);
        setValidating(false);
      });
    } catch {
      setValidation({ count: 0, code: "INVALID_CSV" });
      setValidating(false);
    }
  };
  const nameError =
    upload.error &&
    ["DATASET_NAME_TAKEN", "NAME_REQUIRED"].includes(upload.error.code)
      ? t(`studio.evalNew.upload.errors.${upload.error.code}`)
      : undefined;
  const fileCode =
    validation?.code ??
    (upload.error &&
    [
      "INVALID_FILE_TYPE",
      "FILE_TOO_LARGE",
      "INVALID_ENCODING",
      "INVALID_CSV",
      "EMPTY_FILE",
      "TOO_MANY_ROWS",
      "MISSING_REQUIRED_COLUMNS",
      "UNSUPPORTED_COLUMNS",
      "BLANK_REQUIRED_CELLS",
    ].includes(upload.error.code)
      ? upload.error.code
      : undefined);
  const fileError = fileCode
    ? t(`studio.evalNew.upload.errors.${fileCode}`, {
        columns: (
          validation?.missing ??
          validation?.unsupported ??
          upload.error?.missing ??
          upload.error?.unsupported ??
          []
        ).join(", "),
      })
    : undefined;
  const isValid =
    canUpload &&
    name.trim() &&
    file &&
    validation &&
    !isValidating &&
    !fileError &&
    !nameError;
  const status = isValidating
    ? t("studio.evalNew.upload.validating")
    : upload.isBusy
      ? t(`studio.evalNew.upload.phase.${upload.phase}`)
      : "";
  const hasSystemError = upload.error && !fileError && !nameError;
  const submitLabel = upload.isBusy
    ? t("studio.evalNew.upload.pending")
    : hasSystemError
      ? t("studio.evalNew.upload.retry")
      : t("studio.evalNew.upload.submit");
  const formatHint = (
    <Tooltip
      describeChild
      title={t("studio.evalNew.upload.formatHint")}
    >
      <span
        role="img"
        tabIndex={0}
        aria-label={t("studio.evalNew.upload.formatLabel")}
      >
        <InformationCircleIcon aria-hidden="true" />
      </span>
    </Tooltip>
  );

  return (
    <Dialog
      isOpen
      title={t("studio.evalNew.upload.dialogTitle")}
      onClose={() => {
        if (!upload.isBusy) onClose();
      }}
      primaryCallToActionComponent={
        <Button
          label={submitLabel}
          variant="primary"
          isDisabled={!isValid || upload.isBusy}
          startIcon={upload.isBusy ? <CircularProgress /> : undefined}
          onClick={() => {
            if (isValid && file)
              void upload.start({
                name: name.trim(),
                description: description.trim(),
                file,
              });
          }}
        />
      }
      secondaryCallToActionComponent={
        <Button
          label={t("studio.evalNew.cancel")}
          variant="secondary"
          isDisabled={upload.isBusy}
          onClick={() => {
            if (!upload.isBusy) onClose();
          }}
        />
      }
    >
      <div className={styles.content}>
        <Stack spacing={3}>
          <div>
            <p className="text-muted-foreground">
              {t("studio.evalNew.upload.intro")}
            </p>
            <Box sx={uploadStyles.template}>
              <a
                href="/templates/golden-dataset.csv"
                download="golden-dataset.csv"
              >
                <DownloadIcon aria-hidden="true" />{" "}
                {t("studio.evalNew.upload.template")}
              </a>
            </Box>
          </div>
          <div ref={focusName}>
            <TextField
              isFullWidth
              label={t("studio.evalNew.upload.name")}
              value={name}
              placeholder={t("studio.evalNew.upload.namePlaceholder")}
              hasInitialFocus
              isReadOnly={upload.isBusy}
              errorMessage={nameError}
              onChange={(event) => {
                setName(event.target.value);
                if (nameError) upload.reset();
              }}
            />
          </div>
          <TextField
            isFullWidth
            label={t("studio.evalNew.upload.description")}
            placeholder={t("studio.evalNew.upload.descriptionPlaceholder")}
            value={description}
            isMultiline
            isOptional
            isReadOnly={upload.isBusy}
            onChange={(event) => {
              setDescription(event.target.value);
            }}
          />
          <div
            ref={uploaderRef}
            className={styles.uploader}
          >
            <Box sx={uploadStyles.fileHeading}>
              <span aria-hidden="true">
                {t("studio.evalNew.upload.csvLabel")}
              </span>
              {formatHint}
            </Box>
            {!file ? (
              <Box sx={uploadStyles.uploader}>
                <div className={styles.picker}>
                  <FileUploader
                    id={fileId}
                    type="single"
                    variant="dragAndDropWithIcon"
                    isFullWidth
                    isDisabled={upload.isBusy}
                    acceptedFileTypes={[".csv"]}
                    value={[]}
                    label={t("studio.evalNew.upload.csvLabel")}
                    hint={t("studio.evalNew.upload.limitHint")}
                    errorMessage={file ? undefined : fileError}
                    onChange={select}
                  />
                </div>
              </Box>
            ) : (
              <Box sx={uploadStyles.selectedFileHeading}>
                <label
                  htmlFor={fileId}
                  className="sr-only"
                >
                  {t("studio.evalNew.upload.csvLabel")}
                </label>
                <p
                  id={`${fileId}-hint`}
                  className="text-muted-foreground"
                >
                  {t("studio.evalNew.upload.limitHint")}
                </p>
                <input
                  ref={replacementInputRef}
                  id={fileId}
                  type="file"
                  accept=".csv"
                  hidden
                  disabled={upload.isBusy}
                  aria-describedby={
                    fileError
                      ? `${fileId}-hint ${fileId}-error`
                      : `${fileId}-hint`
                  }
                  onChange={(event) => {
                    const files = Array.from(event.currentTarget.files ?? []);
                    event.currentTarget.value = "";
                    if (files.length) select(files);
                  }}
                />
              </Box>
            )}
            {file && (
              <Box
                sx={
                  fileError
                    ? { ...uploadStyles.fileCard, ...uploadStyles.invalidCard }
                    : uploadStyles.fileCard
                }
              >
                <div className="text-muted-foreground">
                  <p>{file.name}</p>
                  <p>
                    {new Intl.NumberFormat(undefined, {
                      maximumFractionDigits: 1,
                    }).format(file.size / 1024)}{" "}
                    {t("studio.evalNew.upload.kb")} ·{" "}
                    {isValidating || upload.isBusy
                      ? status
                      : t(
                          fileError
                            ? "studio.evalNew.upload.invalid"
                            : "studio.evalNew.upload.questionCount",
                          { count: validation?.count ?? 0 },
                        )}
                  </p>
                </div>
                <Box sx={uploadStyles.fileActions}>
                  <Button
                    buttonRef={replaceButtonRef}
                    label={t("studio.evalNew.upload.replace")}
                    ariaDescribedBy={
                      fileError
                        ? `${fileId}-hint ${fileId}-error`
                        : `${fileId}-hint`
                    }
                    variant="floatingAction"
                    isDisabled={upload.isBusy}
                    onClick={() => replacementInputRef.current?.click()}
                  />
                  <Button
                    label={t("studio.evalNew.upload.remove")}
                    variant="floatingAction"
                    isDisabled={upload.isBusy}
                    onClick={() => select([])}
                  />
                </Box>
              </Box>
            )}
            {file && fileError && (
              <Box
                id={`${fileId}-error`}
                sx={uploadStyles.fileError}
              >
                {fileError}
              </Box>
            )}
          </div>
          <div
            role="status"
            aria-live="polite"
            aria-atomic="true"
            className={fileError || file ? "sr-only" : undefined}
          >
            {fileError || status}
          </div>
          {hasSystemError && (
            <DismissibleCallout
              severity="error"
              role="alert"
              text={t(
                upload.error?.code === "FORBIDDEN"
                  ? "studio.evalNew.upload.errors.FORBIDDEN"
                  : "studio.evalNew.upload.failure",
              )}
            />
          )}
        </Stack>
      </div>
    </Dialog>
  );
}
