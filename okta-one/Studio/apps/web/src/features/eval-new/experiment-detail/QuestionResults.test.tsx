import { act, fireEvent, render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import type { DataGetDataType } from "@okta/odyssey-react-mui/labs";
import { QuestionResults } from "./QuestionResults";
import {
  emptyQuestionFilters,
  type QuestionRow,
} from "./question-results-model";

type TableProps = {
  additionalActionButton?: ReactNode;
  getData: (params: DataGetDataType) => QuestionRow[];
  onPaginationChange: (params: { pageIndex: number; pageSize: number }) => void;
  currentPage: number;
};

const mockTable = jest.fn((props: TableProps) => props.additionalActionButton);
const mockAccess = {
  isSuperAdmin: true,
  isLoading: false,
  error: null as string | null,
};

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => mockAccess,
}));
jest.mock("@/components/common/listing/organisms/ListingDataViewTable", () => ({
  ListingDataViewTable: (props: TableProps) => mockTable(props),
}));
jest.mock("@/components/common/details-drawer/SubtitleDrawer", () => ({
  SubtitleDrawer: () => null,
}));

it("resets pagination when a search narrows the results", () => {
  const onFiltersChange = jest.fn();
  const rows = Array.from({ length: 25 }, (_, index) => ({
    question: index === 0 ? "needle" : `other ${index}`,
  }));
  render(
    <QuestionResults
      rows={rows}
      sessionId="session-1"
      filters={emptyQuestionFilters}
      onFiltersChange={onFiltersChange}
    />,
  );
  const table = () => mockTable.mock.lastCall![0];
  act(() => table().onPaginationChange({ pageIndex: 3, pageSize: 10 }));

  let matching: QuestionRow[] = [];
  act(() => {
    matching = table().getData({
      page: 3,
      resultsPerPage: 10,
      search: "needle",
      filters: [],
      sort: [],
    });
  });

  expect(onFiltersChange).toHaveBeenCalledWith({
    ...emptyQuestionFilters,
    search: "needle",
  });
  expect(matching).toHaveLength(1);
  expect(table().currentPage).toBe(1);
});

it("keeps a real multi-select selection instead of clearing it to an empty array", () => {
  const onFiltersChange = jest.fn();
  const rows = [
    { question: "a", expected_skill: "Support" },
    { question: "b", expected_skill: "HR" },
  ];
  render(
    <QuestionResults
      rows={rows}
      sessionId="session-1"
      filters={emptyQuestionFilters}
      onFiltersChange={onFiltersChange}
    />,
  );
  const table = () => mockTable.mock.lastCall![0];

  let matching: QuestionRow[] = [];
  act(() => {
    // Odyssey's multi-select checkbox filter emits an array of the selected
    // `{ label, value }` option objects, not bare strings.
    matching = table().getData({
      page: 1,
      resultsPerPage: 10,
      filters: [
        { id: "expected", value: [{ value: "Support", label: "Support" }] },
      ],
      sort: [],
    });
  });

  expect(onFiltersChange).toHaveBeenCalledWith({
    ...emptyQuestionFilters,
    expected: ["Support"],
  });
  expect(matching).toHaveLength(1);
});

// BTGAI-3954: the results export is for Super Admins only.
describe("results download", () => {
  const rows = [{ question: "a" }, { question: "b" }];
  const setup = () =>
    render(
      <QuestionResults
        rows={rows}
        sessionId="session-1"
        filters={emptyQuestionFilters}
        onFiltersChange={jest.fn()}
      />,
    );
  const button = () => screen.getByRole("button", { name: "Download results" });

  beforeEach(() => {
    mockAccess.isSuperAdmin = true;
    mockAccess.isLoading = false;
    mockAccess.error = null;
  });

  it("is enabled for a Super Admin", () => {
    setup();
    expect(button()).toHaveAttribute("aria-disabled", "false");
  });

  it("does not start a download when a non-Super Admin clicks it", () => {
    // Odyssey marks a disabled button with aria-disabled and swallows the click; check that too,
    // since the attribute alone would not prove the export cannot run.
    const createObjectURL = jest.fn(() => "blob:test");
    Object.assign(URL, { createObjectURL, revokeObjectURL: jest.fn() });
    mockAccess.isSuperAdmin = false;
    setup();
    fireEvent.click(button());
    expect(createObjectURL).not.toHaveBeenCalled();
  });

  it("does start a download when a Super Admin clicks it", () => {
    const createObjectURL = jest.fn(() => "blob:test");
    Object.assign(URL, { createObjectURL, revokeObjectURL: jest.fn() });
    setup();
    fireEvent.click(button());
    expect(createObjectURL).toHaveBeenCalled();
  });

  it("is disabled for anyone who is not a Super Admin", () => {
    mockAccess.isSuperAdmin = false;
    setup();
    expect(button()).toHaveAttribute("aria-disabled", "true");
  });

  it("stays disabled while access is still loading", () => {
    // isSuperAdmin can read true from a stale or optimistic answer before loading finishes.
    mockAccess.isLoading = true;
    setup();
    expect(button()).toHaveAttribute("aria-disabled", "true");
  });

  it("stays disabled when access failed to load", () => {
    mockAccess.error = "boom";
    setup();
    expect(button()).toHaveAttribute("aria-disabled", "true");
  });

  it("is still disabled for a Super Admin when there is nothing to download", () => {
    render(
      <QuestionResults
        rows={[]}
        sessionId="session-1"
        filters={emptyQuestionFilters}
        onFiltersChange={jest.fn()}
      />,
    );
    expect(button()).toHaveAttribute("aria-disabled", "true");
  });
});

// BTGAI-3802: the HITL column shows what a paused run asked a person.
describe("HITL column", () => {
  type Column = {
    id?: string;
    header: string;
    Cell: (props: { row: { original: QuestionRow } }) => ReactNode;
    accessorFn?: (entry: QuestionRow) => unknown;
  };
  const columnsOf = (props: unknown) =>
    (props as { tableLayoutOptions: { columns: Column[] } }).tableLayoutOptions
      .columns;
  const rows = [
    {
      question: "paused",
      hitl_interrupted: true,
      hitl_response: "Which environment?",
    },
    { question: "done", hitl_interrupted: false, hitl_response: "" },
  ];
  const setup = () =>
    render(
      <QuestionResults
        rows={rows}
        sessionId="session-1"
        filters={emptyQuestionFilters}
        onFiltersChange={jest.fn()}
      />,
    );

  it("is the last column, so the existing columns keep their positions", () => {
    setup();
    const columns = columnsOf(mockTable.mock.lastCall![0]);

    expect(columns.at(-1)?.header).toBe("HITL");
    expect(columns.slice(0, -1).map((column) => column.header)).not.toContain(
      "HITL",
    );
  });

  it("shows the pause prompt for a paused run and a dash for one that ran through", () => {
    setup();
    const hitl = columnsOf(mockTable.mock.lastCall![0]).at(-1)!;
    const entry = (index: number) =>
      ({ index, row: rows[index] }) as unknown as QuestionRow;

    render(<>{hitl.Cell({ row: { original: entry(0) } })}</>);
    expect(screen.getByText("Which environment?")).toBeVisible();

    render(<>{hitl.Cell({ row: { original: entry(1) } })}</>);
    expect(screen.getByText("-")).toBeVisible();
  });

  it("does not change which rows the table has, so counts and filters are unaffected", () => {
    setup();
    const table = () => mockTable.mock.lastCall![0];
    let all: QuestionRow[] = [];
    act(() => {
      all = table().getData({
        page: 1,
        resultsPerPage: 10,
        filters: [],
        sort: [],
      });
    });

    expect(all).toHaveLength(2);
  });
});

// BTGAI-3912: the question is one line, and the row opens to show everything the table cuts off.
describe("single-line cells and expanded row", () => {
  type Options = {
    renderDetailPanel?: (props: {
      row: { original: QuestionRow };
    }) => ReactNode;
  };
  const row = {
    question: "Which environment should I deploy this to?",
    expected_skill: "Deploy",
    routed_skill: "Support",
    routed_skills: ["Support", "Deploy"],
    match: false,
    hitl_response: "Which environment?",
  };
  const setup = () =>
    render(
      <QuestionResults
        rows={[row]}
        sessionId="session-1"
        filters={emptyQuestionFilters}
        onFiltersChange={jest.fn()}
      />,
    );

  it("opens a row to show the question and every value the table shortens", () => {
    setup();
    const options = (
      mockTable.mock.lastCall![0] as unknown as { tableLayoutOptions: Options }
    ).tableLayoutOptions;
    expect(options.renderDetailPanel).toBeDefined();

    render(
      <>
        {options.renderDetailPanel!({
          row: { original: { index: 0, row } as unknown as QuestionRow },
        })}
      </>,
    );

    const detail = screen.getByLabelText(row.question);
    expect(detail).toHaveTextContent(row.question);
    expect(detail).toHaveTextContent("Deploy");
    expect(detail).toHaveTextContent("Support, Deploy");
    expect(detail).toHaveTextContent("Misrouted");
    expect(detail).toHaveTextContent("Which environment?");
  });

  type TableColumn = {
    id?: string;
    Cell: (props: { row: { original: QuestionRow } }) => ReactNode;
    muiTableHeadCellProps?: { sx?: unknown };
    muiTableBodyCellProps?: { sx?: unknown };
  };
  const columnById = (id: string) =>
    (
      mockTable.mock.lastCall![0] as unknown as {
        tableLayoutOptions: { columns: TableColumn[] };
      }
    ).tableLayoutOptions.columns.find((column) => column.id === id)!;
  const entry = (overrides: object) =>
    ({ index: 0, row: { ...row, ...overrides } }) as unknown as QuestionRow;

  // BTGAI-3538: the routing cell shows expected and actual, without a "Misrouted" tag.
  it("shows expected and actual skill in the routing cell with no Misrouted tag", () => {
    setup();
    const cell = columnById("expected_skill");

    render(<>{cell.Cell({ row: { original: entry({}) } })}</>);

    expect(screen.getAllByText(/Deploy/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Support, Deploy/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Misrouted/)).toBeNull();
  });

  // BTGAI-3538: a long HITL prompt is one line like the question, with no show more/less toggle.
  it("shows a long HITL prompt on one line with no toggle", () => {
    setup();
    const longPrompt = "Which environment should I deploy this to? ".repeat(8);

    const { container } = render(
      <>
        {columnById("hitl").Cell({
          row: { original: entry({ hitl_response: longPrompt }) },
        })}
      </>,
    );
    // Scoped to the cell: the mocked table also renders its own Download button.
    const cell = within(container);

    expect(cell.queryByRole("button")).toBeNull();
    expect(cell.queryByText(/Show more|Show less/)).toBeNull();
    expect(cell.getByText(longPrompt.trim())).toBeVisible();
  });

  // BTGAI-3538: the question stays in view while the other columns scroll past it.
  it("pins the question column to the left, header and cells", () => {
    setup();
    const question = columnById("question");

    expect(question.muiTableHeadCellProps?.sx).toMatchObject({
      position: "sticky",
      insetInlineStart: 0,
    });
    expect(question.muiTableBodyCellProps?.sx).toMatchObject({
      position: "sticky",
      insetInlineStart: 0,
    });
    // No other data column is pinned.
    for (const id of ["status", "expected_skill", "hitl"])
      expect(columnById(id).muiTableBodyCellProps).toBeUndefined();
  });

  it("shows a dash for a value the row does not have", () => {
    setup();
    const options = (
      mockTable.mock.lastCall![0] as unknown as { tableLayoutOptions: Options }
    ).tableLayoutOptions;
    const bare = { question: "Only a question" };

    render(
      <>
        {options.renderDetailPanel!({
          row: { original: { index: 0, row: bare } as unknown as QuestionRow },
        })}
      </>,
    );

    expect(screen.getAllByText("-").length).toBeGreaterThan(0);
  });
});
