"use client";

import {
  DataView,
  type DataViewProps,
  type DataTableColumn,
} from "@okta/odyssey-react-mui/labs";
import {
  BorderColorDisplay,
  HueNeutral50,
  HueNeutralWhite,
} from "@okta/odyssey-design-tokens";
import { useMemo } from "react";

type ListingDataViewTableProps<TRow extends object> = Omit<
  DataViewProps<TRow>,
  "availableLayouts" | "initialLayout"
>;

export function ListingDataViewTable<TRow extends object>(
  props: ListingDataViewTableProps<TRow>,
) {
  const tableLayoutOptions = useMemo(
    () =>
      props.tableLayoutOptions
        ? {
            // Studio tables are resizable by default so long text can be read
            // by widening its column; callers may still opt out explicitly.
            hasColumnResizing: true,
            ...props.tableLayoutOptions,
            columns: props.tableLayoutOptions.columns.map<
              DataTableColumn<TRow>
            >((column) => {
              const isActionsColumn =
                column.id === "actions" || column.accessorKey === "actions";
              const stickyClassName = isActionsColumn
                ? "ods-sticky-actions-cell"
                : undefined;

              return {
                ...column,
                accessorKey: column.accessorKey ?? column.id,
                muiTableBodyCellProps: (context) => {
                  const resolved =
                    (typeof column.muiTableBodyCellProps === "function"
                      ? column.muiTableBodyCellProps(context)
                      : column.muiTableBodyCellProps) ?? {};
                  return {
                    align: "left",
                    ...resolved,
                    className:
                      [resolved.className, stickyClassName]
                        .filter(Boolean)
                        .join(" ") || undefined,
                    sx: isActionsColumn
                      ? {
                          backgroundColor: HueNeutralWhite,
                          insetInlineEnd: 0,
                          position: "sticky",
                          zIndex: 1,
                          "tr:hover &": {
                            backgroundColor: `${HueNeutral50} !important`,
                          },
                          "tr:focus-within &": {
                            backgroundColor: `${HueNeutral50} !important`,
                          },
                          ...resolved.sx,
                        }
                      : resolved.sx,
                  };
                },
                muiTableHeadCellProps: (context) => {
                  const resolved =
                    (typeof column.muiTableHeadCellProps === "function"
                      ? column.muiTableHeadCellProps(context)
                      : column.muiTableHeadCellProps) ?? {};
                  return {
                    align: "left",
                    ...resolved,
                    className:
                      [resolved.className, stickyClassName]
                        .filter(Boolean)
                        .join(" ") || undefined,
                    sx: {
                      backgroundColor: "transparent",
                      borderInlineEnd: "none",
                      borderBlockEnd: `1px solid ${BorderColorDisplay}`,
                      letterSpacing: "normal",
                      fontWeight: 500,
                      ...(isActionsColumn
                        ? {
                            backgroundColor: `${HueNeutral50} !important`,
                            insetInlineEnd: 0,
                            position: "sticky",
                            zIndex: 2,
                          }
                        : {}),
                      ...resolved.sx,
                    },
                  };
                },
              };
            }),
          }
        : undefined,
    [props.tableLayoutOptions],
  );

  return (
    <DataView<TRow>
      availableLayouts={["table"]}
      initialLayout="table"
      {...props}
      tableLayoutOptions={tableLayoutOptions}
    />
  );
}
