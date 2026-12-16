import type { Meta, StoryObj } from "@storybook/nextjs";
import { useRouter } from "@storybook/nextjs/navigation.mock";
import { fn } from "storybook/test";
import { ListingPageTemplate } from "@/components/common/listing";
import type { ListingColumn, ListingFilter } from "@/components/common/listing";
import { translate as t } from "@/locales/translator";

type DatasetRow = {
  id: string;
  name: string;
  lastRun: string;
  uploadedOn: string;
  questions: number;
  runBy: string;
  uploadedBy: string;
};

const rows: DatasetRow[] = [
  {
    id: "support",
    name: "Support evaluation",
    lastRun: "2026-09-28T10:00:00Z",
    uploadedOn: "2026-09-20T10:00:00Z",
    questions: 120,
    runBy: "alex@okta.com",
    uploadedBy: "alex@okta.com",
  },
  {
    id: "legal",
    name: "Legal intake",
    lastRun: "2026-09-27T10:00:00Z",
    uploadedOn: "2026-09-21T10:00:00Z",
    questions: 84,
    runBy: "sam@okta.com",
    uploadedBy: "sam@okta.com",
  },
  {
    id: "finance",
    name: "Finance policy",
    lastRun: "2026-09-26T10:00:00Z",
    uploadedOn: "2026-09-22T10:00:00Z",
    questions: 45,
    runBy: "alex@okta.com",
    uploadedBy: "sam@okta.com",
  },
  {
    id: "hr",
    name: "HR onboarding",
    lastRun: "2026-09-25T10:00:00Z",
    uploadedOn: "2026-09-23T10:00:00Z",
    questions: 12,
    runBy: "sam@okta.com",
    uploadedBy: "alex@okta.com",
  },
  {
    id: "escalation",
    name: "Escalation evaluation",
    lastRun: "2026-09-28T07:14:32Z",
    uploadedOn: "2026-09-28T04:45:14Z",
    questions: 90,
    runBy: "hrishikesh.kumar@okta.com",
    uploadedBy: "",
  },
  {
    id: "test-ds",
    name: "Test dataset",
    lastRun: "",
    uploadedOn: "2026-09-26T22:02:45Z",
    questions: 344,
    runBy: "",
    uploadedBy: "uthaiah.bb@okta.com",
  },
];

const columns: ListingColumn<DatasetRow>[] = [
  {
    id: "name",
    header: t("studio.evalNew.preview.datasetExperiment"),
    accessor: (row) => row.name,
    sortValue: (row) => row.name,
  },
  {
    id: "questions",
    header: t("studio.evalNew.columns.questions"),
    accessor: (row) => row.questions,
    sortValue: (row) => row.questions,
  },
  {
    id: "lastRun",
    header: t("studio.evalNew.columns.lastRun"),
    accessor: (row) => row.lastRun,
    renderCell: (row) =>
      row.lastRun
        ? new Date(row.lastRun).toLocaleDateString()
        : t("studio.evalNew.missing"),
    sortValue: (row) => (row.lastRun ? Date.parse(row.lastRun) : undefined),
  },
  {
    id: "runBy",
    header: t("studio.evalNew.columns.runBy"),
    accessor: (row) => row.runBy,
  },
  {
    id: "uploadedBy",
    header: t("studio.evalNew.columns.uploadedBy"),
    accessor: (row) => row.uploadedBy,
  },
  {
    id: "uploadedOn",
    header: t("studio.evalNew.columns.uploadedOn"),
    accessor: (row) => row.uploadedOn,
    renderCell: (row) => new Date(row.uploadedOn).toLocaleDateString(),
    sortValue: (row) => Date.parse(row.uploadedOn),
  },
];

const filters: ListingFilter<DatasetRow>[] = [
  ...(["runBy", "uploadedBy"] as const).map(
    (id): ListingFilter<DatasetRow> => ({
      id,
      label: t(`studio.evalNew.columns.${id}`),
      variant: "select",
      options: [
        {
          value: "mine",
          label: t(
            id === "runBy"
              ? "studio.evalNew.filters.myRuns"
              : "studio.evalNew.filters.myDatasets",
          ),
        },
        ...[...new Set(rows.map((row) => row[id]))]
          .sort()
          .map((value) => ({ value, label: value })),
      ],
      matcher: (row, value) =>
        row[id] === (value === "mine" ? "alex@okta.com" : value),
    }),
  ),
];

const meta = {
  title: "Evaluations/Dataset filters",
  component: ListingPageTemplate<DatasetRow, DatasetRow[]>,
  parameters: { nextjs: { appDirectory: true } },
} satisfies Meta<typeof ListingPageTemplate<DatasetRow, DatasetRow[]>>;

export default meta;
type Story = StoryObj<typeof meta>;

export const FilterableDatasets: Story = {
  loaders: [
    () => {
      useRouter.mockReturnValue({
        push: fn(),
        replace: fn(),
        forward: fn(),
        back: fn(),
        prefetch: fn(),
        refresh: fn(),
      });
      return {};
    },
  ],
  args: {
    title: t("studio.evalNew.datasets"),
    columns,
    filters,
    getRowId: (row) => row.id,
    source: { type: "data", rows },
    pagination: { pageSize: 10 },
  },
};
