import { render } from "@testing-library/react";
import type {
  DataTableColumn,
  DataViewProps,
} from "@okta/odyssey-react-mui/labs";

import { ListingDataViewTable } from "./ListingDataViewTable";

type Row = { name: string };
const mockDataView = jest.fn();

jest.mock("@okta/odyssey-react-mui/labs", () => ({
  DataView: (props: DataViewProps<Row>) => {
    mockDataView(props);
    return null;
  },
}));

function renderColumn(column: DataTableColumn<Row>, first = false) {
  render(
    <ListingDataViewTable<Row>
      getData={() => []}
      tableLayoutOptions={{
        columns: first ? [column] : [{ id: "first", header: "First" }, column],
      }}
    />,
  );
  const props = mockDataView.mock.lastCall![0] as DataViewProps<Row>;
  return props.tableLayoutOptions!.columns[first ? 0 : 1];
}

function resolveCellProps(column: DataTableColumn<Row>) {
  const body = column.muiTableBodyCellProps;
  const head = column.muiTableHeadCellProps;
  if (typeof body !== "function" || typeof head !== "function") {
    throw new Error("Expected cell prop resolvers");
  }
  // Opaque MRT contexts are forwarded unchanged by the wrapper.
  const bodyContext = {} as Parameters<typeof body>[0];
  const headContext = {} as Parameters<typeof head>[0];
  return {
    body: body(bodyContext),
    head: head(headContext),
    bodyContext,
    headContext,
  };
}

beforeEach(() => mockDataView.mockClear());

it("preserves DataView as the direct child of its parent layout", () => {
  render(
    <ListingDataViewTable<Row>
      getData={() => []}
      tableLayoutOptions={{ columns: [{ id: "name", header: "Name" }] }}
    />,
  );

  expect(mockDataView).toHaveBeenCalledTimes(1);
});

it("pins custom actions columns while preserving their existing classes", () => {
  const column = renderColumn({
    id: "actions",
    header: "",
    muiTableBodyCellProps: { className: "custom-body" },
    muiTableHeadCellProps: { className: "custom-head" },
  });
  const props = resolveCellProps(column);

  expect(props.body.className).toBe("custom-body ods-sticky-actions-cell");
  expect(props.head.className).toBe("custom-head ods-sticky-actions-cell");
  expect(props.body.sx).toMatchObject({
    insetInlineEnd: 0,
    position: "sticky",
    zIndex: 1,
  });
  expect(props.head.sx).toMatchObject({
    insetInlineEnd: 0,
    position: "sticky",
    zIndex: 2,
  });
});

it("preserves explicit body alignment/styles while defaulting headers to a plain left-aligned style", () => {
  const column = renderColumn(
    {
      id: "name",
      header: "Name",
      muiTableBodyCellProps: { align: "center", sx: { whiteSpace: "nowrap" } },
      muiTableHeadCellProps: () => ({
        align: "right",
        className: "name-header",
      }),
    },
    true,
  );
  const props = resolveCellProps(column);
  expect(props.body).toEqual({ align: "center", sx: { whiteSpace: "nowrap" } });
  expect(props.head).toMatchObject({
    align: "right",
    className: "name-header",
  });
});

it("left-aligns headers and values by default and preserves the accessor fallback", () => {
  const column = renderColumn({ id: "name", header: "Name" });
  expect(column.accessorKey).toBe("name");
  const props = resolveCellProps(column);
  expect(props.body.align).toBe("left");
  expect(props.head.align).toBe("left");
  expect(props.head.sx).toMatchObject({
    backgroundColor: "transparent",
    borderInlineEnd: "none",
    letterSpacing: "normal",
    fontWeight: 500,
  });
});

it("preserves explicit alignment, styles, and accessors", () => {
  const column = renderColumn({
    id: "label",
    accessorKey: "name",
    header: "Name",
    muiTableBodyCellProps: { align: "right", sx: { whiteSpace: "nowrap" } },
    muiTableHeadCellProps: { align: "right", className: "custom-header" },
  });
  expect(column.accessorKey).toBe("name");
  const props = resolveCellProps(column);
  expect(props.body).toEqual({ align: "right", sx: { whiteSpace: "nowrap" } });
  expect(props.head).toMatchObject({
    align: "right",
    className: "custom-header",
  });
});

it("merges a column's own header sx with the shared defaults instead of replacing them", () => {
  const column = renderColumn({
    id: "name",
    header: "Name",
    muiTableHeadCellProps: {
      align: "right",
      sx: { inlineSize: 120, paddingInline: 0 },
    },
  });
  const props = resolveCellProps(column);
  expect(props.head).toMatchObject({
    align: "right",
    sx: {
      inlineSize: 120,
      paddingInline: 0,
      backgroundColor: "transparent",
      borderInlineEnd: "none",
      letterSpacing: "normal",
      fontWeight: 500,
    },
  });
});

it("forwards callback contexts and defaults only unspecified fields", () => {
  const body = jest.fn(() => ({ align: "right" as const }));
  const head = jest.fn(() => ({ className: "custom-header" }));
  const column = renderColumn({
    id: "name",
    header: "Name",
    muiTableBodyCellProps: body,
    muiTableHeadCellProps: head,
  });
  const props = resolveCellProps(column);
  expect(body).toHaveBeenCalledWith(props.bodyContext);
  expect(head).toHaveBeenCalledWith(props.headContext);
  expect(props.body.align).toBe("right");
  expect(props.head).toMatchObject({
    align: "left",
    className: "custom-header",
  });
});
