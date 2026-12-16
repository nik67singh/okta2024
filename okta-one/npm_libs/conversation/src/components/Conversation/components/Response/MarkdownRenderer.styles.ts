import { SxProps, Theme } from "@mui/material";
import {
  Spacing2,
  Spacing3,
  Spacing4,
  TypographyColorBody,
  TypographyFamilyBody,
  TypographySizeBody,
  TypographyWeightBody,
} from "@okta/odyssey-design-tokens";

export const markdownStyles: Record<string, SxProps<Theme>> = {
  root: {
    color: TypographyColorBody,
    fontFamily: TypographyFamilyBody,
    fontSize: TypographySizeBody,
    fontWeight: TypographyWeightBody,
    lineHeight: 1.6,
    wordBreak: "break-word",
    "& p, & li": {
      color: TypographyColorBody,
      fontFamily: TypographyFamilyBody,
      fontSize: TypographySizeBody,
      fontWeight: TypographyWeightBody,
      lineHeight: 1.6,
    },
    "& ul": { listStyleType: "disc" },
    "& ol": { listStyleType: "decimal" },
  },

  heading: {
    marginBlockStart: Spacing3,
    marginBlockEnd: Spacing2,
    fontWeight: 600,
    "&:first-of-type": {
      marginBlockStart: 0,
    },
  },

  paragraph: {
    marginBlockEnd: Spacing2,
    "&:last-child": {
      marginBlockEnd: 0,
    },
  },

  inlineCode: {
    fontFamily: "monospace",
    fontSize: "0.875em",
    backgroundColor: "action.hover",
    padding: "0.125em 0.375em",
    borderRadius: "4px",
    color: "text.primary",
  },

  codeBlock: {
    position: "relative",
    marginBlock: Spacing2,
    borderRadius: "8px",
    overflow: "hidden",
    backgroundColor: "grey.900",
  },

  codeLanguage: {
    position: "absolute",
    top: 0,
    right: 0,
    padding: "4px 12px",
    fontSize: "0.75rem",
    color: "grey.400",
    textTransform: "uppercase",
    letterSpacing: "0.5px",
  },

  pre: {
    margin: 0,
    padding: Spacing3,
    overflow: "auto",
    fontFamily: "monospace",
    fontSize: "0.875rem",
    lineHeight: 1.5,
    color: "grey.100",
    "& code": {
      fontFamily: "inherit",
      fontSize: "inherit",
    },
  },

  tableWrapper: {
    overflowX: "auto",
    marginBlock: Spacing2,
  },

  table: {
    borderCollapse: "collapse",
    width: "100%",
    fontSize: "0.875rem",
  },

  thead: {
    backgroundColor: "action.hover",
  },

  tr: {
    "&:nth-of-type(even)": {
      backgroundColor: "action.hover",
    },
  },

  th: {
    border: "1px solid",
    borderColor: "divider",
    padding: Spacing2,
    textAlign: "left",
    fontWeight: 600,
  },

  td: {
    border: "1px solid",
    borderColor: "divider",
    padding: Spacing2,
    textAlign: "left",
  },

  list: {
    marginBlock: Spacing2,
    paddingInlineStart: Spacing4,
    "&:last-child": {
      marginBlockEnd: 0,
    },
  },

  listItem: {
    marginBlockEnd: "0.25em",
    "&:last-child": {
      marginBlockEnd: 0,
    },
  },

  blockquote: {
    marginBlock: Spacing2,
    marginInline: 0,
    paddingInlineStart: Spacing3,
    borderInlineStart: "4px solid",
    borderColor: "primary.main",
    color: "text.secondary",
    fontStyle: "italic",
  },

  hr: {
    marginBlock: Spacing3,
    border: "none",
    borderTop: "1px solid",
    borderColor: "divider",
  },

  strong: {
    fontWeight: 600,
  },

  em: {
    fontStyle: "italic",
  },
};
