import type { ReactNode } from "react";
import { Heading4, Paragraph } from "@okta/odyssey-react-mui";

export function WorkflowStepContentFrame({
  children,
  description,
  showHeader = true,
  title,
}: {
  children: ReactNode;
  description?: string;
  showHeader?: boolean;
  title: string;
}) {
  return (
    <>
      {showHeader ? <Heading4>{title}</Heading4> : null}
      {showHeader && description ? <Paragraph>{description}</Paragraph> : null}
      {children}
    </>
  );
}
