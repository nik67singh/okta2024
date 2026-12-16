import type { ReactElement, ReactNode } from "react";
import type { BannerProps, Button } from "@okta/odyssey-react-mui";

export type ListingQueryResult<TApiData> = {
  data?: TApiData;
  error?: unknown;
  isError?: boolean;
  isLoading?: boolean;
  isFetching?: boolean;
  refetch?: () => Promise<unknown> | unknown;
};

export type ListingSourceData<TRow> = {
  error?: unknown;
  isLoading?: boolean;
  onRefresh?: () => Promise<unknown> | unknown;
  rows: TRow[];
  type: "data";
};

export type ListingSourceQuery<TApiData, TRow> = {
  options?: unknown;
  selectRows: (data: TApiData) => TRow[];
  type: "query";
  useList: (options?: unknown) => ListingQueryResult<TApiData>;
};

export type ListingSource<TApiData, TRow> =
  ListingSourceData<TRow> | ListingSourceQuery<TApiData, TRow>;

export type ListingAction = {
  isDisabled?: boolean;
  isHidden?: boolean;
  label: string;
  onClick?: () => void;
  startIcon?: ReactElement;
  variant?:
    | "primary"
    | "secondary"
    | "danger"
    | "dangerSecondary"
    | "floating"
    | "floatingAction"
    | "tertiary";
};

export type ListingColumn<TRow> = {
  align?: "left" | "center" | "right";
  accessor?: (row: TRow) => unknown;
  enableSorting?: boolean;
  grow?: boolean | number;
  hasTextWrapping?: boolean;
  header: string;
  /** Optional sentence-case label for sort messages; does not change the visible heading. */
  sortLabel?: string;
  id: string;
  maxSize?: number;
  minSize?: number;
  renderCell?: (row: TRow) => ReactNode;
  size?: number;
  width?: number;
  sortValue?: (row: TRow) => string | number | Date | null | undefined;
};

export type ListingFilterOption = {
  label: string;
  value: string;
};

export type ListingFilterValue =
  string | string[] | ListingFilterOption[] | undefined;

export type ListingFilter<TRow> = {
  description?: string;
  id: string;
  label: string;
  matcher?: (row: TRow, value: string | string[]) => boolean;
  options?: ListingFilterOption[];
  value?: ListingFilterValue;
  variant?: "select" | "multi-select" | "autocomplete" | "text";
};

export type ListingPaginationConfig = {
  hasPageInput?: boolean;
  hasRowCountInput?: boolean;
  hasRowCountLabel?: boolean;
  pageSize?: number;
  paginationType?: "paged" | "loadMore";
};

export type ListingStateConfig = {
  description: string;
  primaryAction?: ListingAction;
  secondaryAction?: ListingAction;
  title: string;
};

export type ListingResolvedState<TRow> = {
  error?: unknown;
  isError: boolean;
  isLoading: boolean;
  refresh?: () => Promise<unknown> | unknown;
  rows: TRow[];
};

export type ListingRowSelectionState = Record<string, boolean>;

export type ListingRowSelectionConfig = {
  initialSelectedRowIds?: ListingRowSelectionState;
  onChange?: (selectedRowIds: ListingRowSelectionState) => void;
  selectedRowIds?: ListingRowSelectionState;
};

export type ListingSearchConfig<TRow> = {
  label: string;
  matcher?: (row: TRow, search: string) => boolean;
};

export type ListingTableConfig<TRow, TApiData = TRow[]> = {
  bulkActionMenuItems?: (selectedRows: Record<string, boolean>) => ReactNode;
  columns: ListingColumn<TRow>[];
  density?: "comfortable" | "compact" | "spacious";
  emptyState?: ListingStateConfig;
  errorState?: ListingStateConfig;
  filters?: ListingFilter<TRow>[] | ((rows: TRow[]) => ListingFilter<TRow>[]);
  getRowId: (row: TRow) => string;
  hasRowSelection?: boolean;
  hasSelectionActions?: boolean;
  isRowSelectionDisabled?: (row: TRow) => boolean;
  mode?: "client" | "server";
  noResultsState?: ListingStateConfig;
  pagination?: ListingPaginationConfig;
  rowActionButtons?: (row: TRow) => ReactElement<typeof Button> | ReactElement;
  rowActionMenuItems?: (row: TRow) => ReactNode;
  renderDetailPanel?: (row: TRow) => ReactNode;
  search?: ListingSearchConfig<TRow>;
  selection?: ListingRowSelectionConfig;
  source: ListingSource<TApiData, TRow>;
  toolbarActions?: ReactNode;
};

export type ListingTabConfig<TRow, TApiData = TRow[]> = {
  id: string;
  isDisabled?: boolean;
  label: string;
  notificationCount?: number;
} & (ListingTableConfig<TRow, TApiData> | { content: ReactNode });

export type ListingNoticeConfig = {
  isDismissible?: boolean;
  onClose?: BannerProps["onClose"];
  role?: BannerProps["role"];
  severity: BannerProps["severity"];
  testId?: string;
  text: string;
};

export type ListingNoticeItem = ReactNode | ListingNoticeConfig;

export type ListingNoticeContent = ListingNoticeItem | ListingNoticeItem[];

type ListingPageBaseProps<TRow> = {
  breadcrumbs?: ReactNode;
  description?: string;
  documentationLink?: string;
  documentationText?: string;
  /** Custom content for the page header action area. When provided, it
   * replaces the configured primary action. */
  headerAction?: ReactElement;
  isDescriptionNoWrap?: boolean;
  isFullWidth?: boolean;
  notice?:
    | ListingNoticeContent
    | ((state: ListingResolvedState<TRow>) => ListingNoticeContent);
  primaryAction?: ListingAction;
  secondaryActions?: ListingAction[];
  tertiaryAction?: ListingAction;
  title: string | ((rows: TRow[]) => string);
};

type ListingTabSelection =
  | {
      tabBasePath: string;
      tabQueryParam?: never;
      activeTabId?: never;
      onTabChange?: never;
    }
  | {
      tabQueryParam: string;
      tabBasePath?: never;
      activeTabId?: never;
      onTabChange?: never;
    }
  | {
      activeTabId: string;
      onTabChange: (id: string) => void;
      tabBasePath?: never;
      tabQueryParam?: never;
    }
  | {
      tabBasePath?: never;
      tabQueryParam?: never;
      activeTabId?: never;
      onTabChange?: never;
    };

export type ListingPageTemplateProps<
  TRow,
  TApiData = TRow[],
> = ListingPageBaseProps<TRow> &
  (
    | {
        content: ReactNode;
        tabs?: never;
        source?: never;
      }
    | (ListingTableConfig<TRow, TApiData> & {
        content?: never;
        tabs?: never;
        tabBasePath?: never;
        tabQueryParam?: never;
        activeTabId?: never;
        onTabChange?: never;
      })
    | ({
        content?: never;
        tabs: Array<ListingTabConfig<TRow, TApiData>>;
      } & ListingTabSelection)
  );
