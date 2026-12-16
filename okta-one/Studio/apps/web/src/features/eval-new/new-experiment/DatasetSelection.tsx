"use client";

import { DismissibleCallout } from "@/components/common/feedback";
import { useEffect, useState } from "react";
import {
  Box,
  Button,
  Paragraph,
  Subordinate,
  TextField,
} from "@okta/odyssey-react-mui";
import { apiClient, type EvalDataset } from "@/lib/apiClient";
import { DatasetPicker } from "./DatasetPicker";
import { datasetPickerText as t } from "./dataset-picker-translations";
import { newExperimentText as text } from "./translations";
import { newExperimentStyles as styles } from "./NewExperiment.styles";

export function DatasetSelection({
  datasetId,
  onChange,
  isDisabled = false,
}: {
  datasetId?: string;
  onChange?: (dataset: EvalDataset | undefined) => void;
  isDisabled?: boolean;
}) {
  const [selected, setSelected] = useState<EvalDataset>();
  const [isOpen, setOpen] = useState(false);
  const query = apiClient.eval.useListDatasets(
    { all: true },
    { enabled: Boolean(datasetId) && !selected },
  );
  const dataset = selected ?? query.data?.find((row) => row.id === datasetId);
  useEffect(() => {
    if (datasetId && query.isSuccess && !selected) onChange?.(dataset);
  }, [dataset, datasetId, onChange, query.isSuccess, selected]);
  return (
    <Box sx={styles.selection}>
      {!dataset && (
        <Paragraph>
          <strong>{text.dataset()}</strong>
        </Paragraph>
      )}
      {!dataset && <Subordinate>{text.datasetHint()}</Subordinate>}
      {datasetId && !selected && query.isPending && (
        <Box role="status">
          <Paragraph>{t.loading()}</Paragraph>
        </Box>
      )}
      {datasetId && !selected && query.isError && (
        <>
          <DismissibleCallout
            severity="error"
            role="alert"
            text={t.error()}
          />
          <Button
            variant="secondary"
            label={t.retry()}
            isDisabled={query.isFetching}
            onClick={() => void query.refetch()}
          />
        </>
      )}
      {datasetId && !dataset && query.isSuccess && (
        <DismissibleCallout
          severity="warning"
          text={t.missing()}
        />
      )}
      {dataset ? (
        <Box sx={styles.selectionRow}>
          <Box sx={styles.selectionValue}>
            <TextField
              label={text.dataset()}
              hint={text.datasetHint()}
              value={dataset.name || t.placeholder()}
              isReadOnly
              isFullWidth
            />
          </Box>
          {selected && (
            <Button
              variant="secondary"
              label={t.update()}
              ariaLabel={t.updateLabel()}
              isDisabled={isDisabled}
              onClick={() => setOpen(true)}
            />
          )}
        </Box>
      ) : (
        <Box sx={styles.selectionRow}>
          <Button
            variant="secondary"
            label={text.select()}
            ariaLabel={text.selectDataset()}
            isDisabled={isDisabled}
            onClick={() => setOpen(true)}
          />
        </Box>
      )}
      {isOpen && (
        <DatasetPicker
          selected={dataset}
          onClose={() => setOpen(false)}
          onConfirm={(value) => {
            setSelected(value);
            onChange?.(value);
            setOpen(false);
          }}
        />
      )}
    </Box>
  );
}
