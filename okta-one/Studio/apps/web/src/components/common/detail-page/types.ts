import type { ReactNode } from "react";
import type { TabItemProps } from "@okta/odyssey-react-mui";

export type DetailPageTab = {
  id: string;
  label: string;
  notificationCount?: number;
  notificationCountMax?: TabItemProps["notificationCountMax"];
  content: ReactNode;
};

type HeaderActions =
  | {
      headerActions?: ReactNode;
      primaryAction?: never;
      secondaryAction?: never;
    }
  | {
      headerActions?: never;
      primaryAction?: ReactNode;
      secondaryAction?: ReactNode;
    };

type TabSelection =
  | { tabBasePath: string; activeTabId?: never; onTabChange?: never }
  | {
      tabBasePath?: never;
      activeTabId: string;
      onTabChange: (id: string) => void;
    };

type PageContent =
  | {
      children: ReactNode;
      tabs?: never;
      tabsLabel?: never;
      tabBasePath?: never;
      activeTabId?: never;
      onTabChange?: never;
    }
  | ({
      children?: never;
      tabs: readonly DetailPageTab[];
      tabsLabel: string;
    } & TabSelection);

export type DetailPageTemplateProps = {
  title: string;
  titleHeadingLevel?: 1 | 3;
  description?: ReactNode;
  descriptionBeforeMetadata?: boolean;
  metadata?: ReactNode;
  backLink?: { href: string; label: string };
  notice?: ReactNode;
  footer?: ReactNode;
  contentVariant?: "framed" | "unframed";
  transparentHeader?: boolean;
  isLoading?: boolean;
  loadingLabel?: string;
  loadingContent?: ReactNode;
} & HeaderActions &
  PageContent;
