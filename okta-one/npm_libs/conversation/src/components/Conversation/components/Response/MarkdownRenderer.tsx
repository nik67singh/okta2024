"use client";

import { FC, memo, useMemo } from "react";
import {
  Box,
  Link,
  Heading1,
  Heading2,
  Heading3,
  Heading4,
  Heading5,
  Heading6,
  Paragraph,
} from "@okta/odyssey-react-mui";
import ReactMarkdown, { Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { toSafeNavigationUrl } from "../../../../lib/safeNavigationUrl";
import { markdownStyles } from "./MarkdownRenderer.styles";

export namespace MarkdownRenderer {
  export interface Props {
    children: string;
  }
}

const components: Components = {
  h1: ({ children }) => <Heading1>{children}</Heading1>,
  h2: ({ children }) => <Heading2>{children}</Heading2>,
  h3: ({ children }) => <Heading3>{children}</Heading3>,
  h4: ({ children }) => <Heading4>{children}</Heading4>,
  h5: ({ children }) => <Heading5>{children}</Heading5>,
  h6: ({ children }) => <Heading6>{children}</Heading6>,

  p: ({ children }) => <Paragraph>{children}</Paragraph>,

  a: ({ href, children }) => {
    const safeHref = toSafeNavigationUrl(href, { allowRootRelative: true });
    if (!safeHref) {
      return <Box component="span">{children}</Box>;
    }

    return (
      <Link href={safeHref} target="_blank" rel="noopener noreferrer">
        {children}
      </Link>
    );
  },

  code: ({ className, children, node }) => {
    const isBlock =
      node?.position?.start.line !== node?.position?.end.line || !!className;
    const language = className?.replace("language-", "") || "";

    if (!isBlock) {
      return (
        <Box component="code" sx={markdownStyles.inlineCode}>
          {children}
        </Box>
      );
    }

    return (
      <Box sx={markdownStyles.codeBlock}>
        {language && <Box sx={markdownStyles.codeLanguage}>{language}</Box>}
        <Box component="pre" sx={markdownStyles.pre}>
          <code>{children}</code>
        </Box>
      </Box>
    );
  },

  pre: ({ children }) => <>{children}</>,

  table: ({ children }) => (
    <Box sx={markdownStyles.tableWrapper}>
      <Box component="table" sx={markdownStyles.table}>
        {children}
      </Box>
    </Box>
  ),

  thead: ({ children }) => (
    <Box component="thead" sx={markdownStyles.thead}>
      {children}
    </Box>
  ),

  tbody: ({ children }) => <tbody>{children}</tbody>,

  tr: ({ children }) => (
    <Box component="tr" sx={markdownStyles.tr}>
      {children}
    </Box>
  ),

  th: ({ children }) => (
    <Box component="th" sx={markdownStyles.th}>
      {children}
    </Box>
  ),

  td: ({ children }) => (
    <Box component="td" sx={markdownStyles.td}>
      {children}
    </Box>
  ),

  ul: ({ children }) => (
    <Box component="ul" sx={markdownStyles.list}>
      {children}
    </Box>
  ),

  ol: ({ children }) => (
    <Box component="ol" sx={markdownStyles.list}>
      {children}
    </Box>
  ),

  li: ({ children }) => (
    <Box component="li" sx={markdownStyles.listItem}>
      {children}
    </Box>
  ),

  blockquote: ({ children }) => (
    <Box component="blockquote" sx={markdownStyles.blockquote}>
      {children}
    </Box>
  ),

  hr: () => <Box component="hr" sx={markdownStyles.hr} />,

  strong: ({ children }) => (
    <Box component="strong" sx={markdownStyles.strong}>
      {children}
    </Box>
  ),

  em: ({ children }) => (
    <Box component="em" sx={markdownStyles.em}>
      {children}
    </Box>
  ),
};

/**
 * Normalizes angle-bracket links into markdown link syntax.
 * Supports Slack-style labeled links (<url|label>) and bare links (<url>).
 * Labeled links are processed first so they are not re-matched as bare links.
 */
export function preprocessContent(content: string): string {
  const normalizedBullets = content
    .split(/(```[\s\S]*?```|~~~[\s\S]*?~~~|`[^`\n]*`)/g)
    .map((segment, index) =>
      index % 2 === 1
        ? segment
        : segment.replace(/(^|[ \t]+)•[ \t]+/gm, (_match, prefix: string) =>
            prefix ? "\n- " : "- ",
          ),
    )
    .join("");

  return normalizedBullets
    .replace(/<(https?:\/\/[^|>]+)\|([^>]+)>/g, "[$2]($1)")
    .replace(/<(https?:\/\/[^>]+)>/g, "[$1]($1)");
}

const MarkdownRendererComponent: FC<MarkdownRenderer.Props> = ({
  children,
}) => {
  const processedContent = useMemo(
    () => preprocessContent(children),
    [children],
  );

  return (
    <Box sx={markdownStyles.root} data-testid="markdown">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {processedContent}
      </ReactMarkdown>
    </Box>
  );
};
MarkdownRendererComponent.displayName = "MarkdownRenderer";

export const MarkdownRenderer = memo(MarkdownRendererComponent);
