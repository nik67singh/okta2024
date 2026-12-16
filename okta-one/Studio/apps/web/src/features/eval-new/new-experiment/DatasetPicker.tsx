"use client";

import { DismissibleCallout } from "@/components/common/feedback";
import { useCallback, useId, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Box, Button, Paragraph, Radio } from "@okta/odyssey-react-mui";
import {
  type DataGetDataType,
  type DataFilter,
} from "@okta/odyssey-react-mui/labs";
import { SubtitleDrawer } from "@/components/common/details-drawer/SubtitleDrawer";
import { PlainTextTooltip } from "@/components/common/listing";
import { EmptyTableCell } from "@/components/common/listing/atoms/EmptyTableCell";
import { ListingDataViewTable } from "@/components/common/listing/organisms/ListingDataViewTable";
import { apiClient, type EvalDataset } from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";
import { MINE_FILTER_VALUE } from "@/features/eval-new/shared/filter-values";
import { UploadDatasetDialog } from "../dataset-experiments/UploadDatasetDialog";
import { formatDate } from "../dataset-experiments/detail-utils";
import { getDateTime } from "@/lib/format-date-time";
import { datasetPickerText as t } from "./dataset-picker-translations";
import { newExperimentText as text } from "./translations";
import { agentPickerStyles as styles } from "./AgentPicker.styles";

const EMPTY: EvalDataset[] = [];
type Props = {
  selected?: EvalDataset;
  onClose: () => void;
  onConfirm: (dataset: EvalDataset) => void;
};

export function DatasetPicker({ selected, onClose, onConfirm }: Props) {
  const groupName = useId();
  const templateLink = useRef<HTMLAnchorElement>(null);
  const query = apiClient.eval.useListDatasets({ all: true });
  const queryClient = useQueryClient();
  const access = useCapabilityContext();
  const canUpload = !access.isLoading && access.canUsePolicy("dataset:upload");
  const rows = query.data ?? EMPTY;
  const [choice, setChoice] = useState(selected);
  const [total, setTotal] = useState<number>();
  const [uploadOpen, setUploadOpen] = useState(false);
  const [tableVersion, setTableVersion] = useState(0);
  const getData = useCallback(
    async ({
      page = 1,
      resultsPerPage = 10,
      search,
      filters,
      sort,
    }: DataGetDataType) => {
      const term = search?.trim().toLowerCase() || "";
      const matching = rows.filter(
        (row) =>
          (!term ||
            [row.name, row.description].some((value) =>
              value?.toLowerCase().includes(term),
            )) &&
          (filters ?? []).every(
            (filter) =>
              !filter.value ||
              (filter.value === MINE_FILTER_VALUE
                ? Boolean(access.access?.email) &&
                  row.uploaded_by?.toLowerCase() ===
                    access.access?.email.toLowerCase()
                : row.uploaded_by === filter.value),
          ),
      );
      const activeSort = sort?.[0];
      if (activeSort) {
        matching.sort((first, second) => {
          const field = activeSort.id as keyof EvalDataset;
          const result =
            field === "example_count"
              ? (first.example_count ?? -1) - (second.example_count ?? -1)
              : field === "updated_at"
                ? (getDateTime(first.updated_at) ?? 0) -
                  (getDateTime(second.updated_at) ?? 0)
                : String(first[field] ?? "").localeCompare(
                    String(second[field] ?? ""),
                  );
          return activeSort.desc ? -result : result;
        });
      }
      await Promise.resolve();
      setTotal(matching.length);
      return matching.slice((page - 1) * resultsPerPage, page * resultsPerPage);
    },
    [rows, access.access?.email],
  );
  const filters = useMemo<DataFilter[]>(
    () => [
      {
        id: "uploaded_by",
        label: t.column("uploadedBy"),
        variant: "select",
        options: access.access?.email
          ? [{ value: MINE_FILTER_VALUE, label: t.myDatasets() }]
          : [],
      },
    ],
    [access.access?.email],
  );
  const columns = useMemo(
    () => [
      {
        id: "selection",
        header: "",
        size: 56,
        minSize: 56,
        maxSize: 56,
        enableSorting: false,
        enableColumnActions: false,
        enableColumnFilter: false,
        enableHiding: false,
        Cell: ({ row }: { row: { original: EvalDataset } }) => (
          <Box sx={styles.selectionCell}>
            <Radio
              name={groupName}
              label={`${t.title()}: ${row.original.name || t.placeholder()}`}
              value={row.original.id}
              isChecked={choice?.id === row.original.id}
              onChange={() => setChoice(row.original)}
            />
          </Box>
        ),
      },
      {
        accessorKey: "name",
        header: t.column("name"),
        size: 240,
        grow: 1,
        enableSorting: true,
      },
      {
        accessorKey: "description",
        header: t.column("description"),
        size: 240,
        enableSorting: true,
        Cell: ({ row }: { row: { original: EvalDataset } }) =>
          row.original.description ? (
            <PlainTextTooltip
              text={row.original.description}
              placement="bottom"
            >
              <span>{row.original.description}</span>
            </PlainTextTooltip>
          ) : (
            <EmptyTableCell placeholder={t.placeholder()} />
          ),
      },
      {
        accessorKey: "example_count",
        header: t.column("questions"),
        size: 120,
        enableSorting: true,
        Cell: ({ row }: { row: { original: EvalDataset } }) =>
          row.original.example_count ?? (
            <EmptyTableCell placeholder={t.placeholder()} />
          ),
      },
      {
        accessorKey: "uploaded_by",
        header: t.column("uploadedBy"),
        size: 180,
        enableSorting: true,
        Cell: ({ row }: { row: { original: EvalDataset } }) =>
          row.original.uploaded_by || (
            <EmptyTableCell placeholder={t.placeholder()} />
          ),
      },
      {
        accessorKey: "updated_at",
        header: t.column("lastUpdated"),
        size: 170,
        enableSorting: true,
        Cell: ({ row }: { row: { original: EvalDataset } }) => {
          const date = formatDate(row.original.updated_at);
          return date === t.placeholder() ? (
            <EmptyTableCell placeholder={date} />
          ) : (
            date
          );
        },
      },
    ],
    [choice?.id, groupName],
  );
  return (
    <>
      <SubtitleDrawer
        isOpen
        title={t.title()}
        subtitle={t.description()}
        ariaLabel={t.close()}
        onClose={() => {
          if (!uploadOpen) onClose();
        }}
        width="min(1200px, 96vw)"
        hasDividers
        secondaryCallToActionComponent={
          <Button
            label={text.cancel()}
            variant="floating"
            onClick={onClose}
          />
        }
        primaryCallToActionComponent={
          <Button
            label={t.confirm()}
            variant="primary"
            isDisabled={!choice || query.isPending || query.isError}
            onClick={() => {
              if (choice) onConfirm(choice);
            }}
          />
        }
      >
        {query.isError ? (
          <>
            <DismissibleCallout
              severity="error"
              role="alert"
              text={t.error()}
            />
            <Button
              label={t.retry()}
              variant="secondary"
              isDisabled={query.isFetching}
              onClick={() => void query.refetch()}
            />
          </>
        ) : (
          <div
            role="radiogroup"
            aria-label={t.title()}
          >
            <ListingDataViewTable<EvalDataset>
              key={tableVersion}
              isLoading={query.isPending}
              getData={getData}
              getRowId={(row) => row.id}
              hasSearch
              searchFieldLabel={t.search()}
              searchDelayTime={300}
              hasFilters
              filters={filters}
              hasPagination
              resultsPerPage={10}
              totalRows={total ?? rows.length}
              isEmpty={!query.isPending && !rows.length}
              isNoResults={!query.isPending && rows.length > 0 && total === 0}
              emptyPlaceholder={<Paragraph>{t.empty()}</Paragraph>}
              noResultsPlaceholder={<Paragraph>{t.noResults()}</Paragraph>}
              additionalActionButton={
                <Box sx={styles.tags}>
                  <a
                    ref={templateLink}
                    href="/templates/golden-dataset.csv"
                    download="golden-dataset.csv"
                    hidden
                  />
                  <Button
                    label={t.template()}
                    variant="secondary"
                    onClick={() => templateLink.current?.click()}
                  />
                  <Button
                    label={t.upload()}
                    variant="secondary"
                    isDisabled={!canUpload}
                    onClick={() => setUploadOpen(true)}
                  />
                </Box>
              }
              tableLayoutOptions={{
                columns,
                hasSorting: true,
                hasColumnResizing: true,
              }}
            />
          </div>
        )}
      </SubtitleDrawer>
      {uploadOpen && (
        <UploadDatasetDialog
          canUpload={canUpload}
          onClose={() => setUploadOpen(false)}
          onUploaded={(dataset) => {
            queryClient.setQueriesData<EvalDataset[]>(
              { queryKey: ["studio", "eval", "datasets"] },
              (previous) => [
                dataset,
                ...(previous ?? []).filter((row) => row.id !== dataset.id),
              ],
            );
            void queryClient
              .invalidateQueries({ queryKey: ["studio", "eval", "datasets"] })
              .then(() => {
                setTotal(undefined);
                setTableVersion((version) => version + 1);
              });
            setChoice(dataset);
            setUploadOpen(false);
          }}
        />
      )}
    </>
  );
}
