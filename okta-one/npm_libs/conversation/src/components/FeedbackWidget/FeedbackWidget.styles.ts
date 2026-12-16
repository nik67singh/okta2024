import { SxProps, Theme } from "@mui/material";
import React from "react";
import {
  Spacing1,
  Spacing2,
  Spacing3,
  Spacing4,
  HueBlue50,
  HueBlue700,
  HueNeutral200,
  HueNeutral500,
  HueNeutral700,
  BorderRadiusMain,
} from "@okta/odyssey-design-tokens";

export const styles: Record<string, SxProps<Theme>> = {
  // ── Feedback bar (idle + submitted) ───────────────────────────────────
  bar: {
    display: "flex",
    alignItems: "center",
    flexWrap: "nowrap",
    gap: Spacing2,
    inlineSize: "fit-content",
    maxInlineSize: "100%",
    mt: Spacing3,
  },
  label: {
    fontSize: "0.8125rem",
    color: HueNeutral500,
  },
  thumbButton: {
    background: "none",
    border: "none",
    cursor: "pointer",
    padding: Spacing1,
    borderRadius: "50%",
    display: "inline-flex",
    alignItems: "center",
    color: HueNeutral500,
    "&:hover": { color: HueBlue700 },
    "&.selected": { color: HueBlue700 },
    "&:disabled": { cursor: "not-allowed", opacity: 0.5 },
  } as SxProps<Theme>,
  thanksText: {
    fontSize: "0.8125rem",
    color: HueNeutral500,
    ml: Spacing1,
  },
  visuallyHidden: {
    position: "absolute",
    width: "1px",
    height: "1px",
    padding: 0,
    margin: "-1px",
    overflow: "hidden",
    clip: "rect(0, 0, 0, 0)",
    whiteSpace: "nowrap",
    border: 0,
  },

  // ── Popover ───────────────────────────────────────────────────────────
  popover: {
    position: "fixed",
    backgroundColor: "white",
    borderRadius: "12px",
    border: `1px solid ${HueNeutral200}`,
    boxSizing: "border-box",
    boxShadow: "0 8px 32px rgba(0,0,0,0.12)",
    padding: Spacing4,
    width: "min(42rem, calc(100vw - 2rem))",
    maxBlockSize: "calc(100dvh - 1rem)",
    display: "flex",
    flexDirection: "column",
    gap: Spacing3,
    overflow: "hidden",
    zIndex: 1300,
  },
  popoverBody: {
    display: "flex",
    flex: "1 1 auto",
    flexDirection: "column",
    gap: Spacing3,
    minBlockSize: 0,
    overflowY: "auto",
    overscrollBehavior: "contain",
    paddingInline: Spacing1,
    scrollbarGutter: "stable",
  },
  popoverTitle: {
    fontWeight: 400,
    fontSize: "0.9375rem",
    color: HueNeutral700,
  },
  popoverHeader: {
    alignItems: "center",
    display: "flex",
    justifyContent: "space-between",
    minBlockSize: "2rem",
  },
  optionsList: {
    display: "flex",
    flexDirection: "column",
    gap: Spacing2,
  },
  disclaimer: {
    fontSize: "0.75rem",
    lineHeight: "21px",
    color: HueNeutral700,
    "& a": {
      color: HueBlue700,
      cursor: "pointer",
      textDecoration: "underline",
      textUnderlineOffset: "2px",
    },
    "& a:focus-visible": {
      outline: `2px solid ${HueBlue700}`,
      outlineOffset: "2px",
    },
  } as SxProps<Theme>,
  agentSelect: {
    width: "100%",
    display: "flex",
    flexDirection: "column",
    gap: Spacing1,
    fontSize: "0.875rem",
    color: HueNeutral700,
    "& .fb-agent-picker": {
      alignItems: "center",
      backgroundColor: "white",
      border: `1px solid ${HueNeutral200}`,
      borderRadius: BorderRadiusMain,
      color: HueNeutral700,
      cursor: "pointer",
      display: "flex",
      font: "inherit",
      justifyContent: "space-between",
      minBlockSize: "42px",
      padding: `${Spacing2} ${Spacing3}`,
      textAlign: "left",
      width: "100%",
    },
    "& .fb-agent-picker:focus-visible, & .fb-agent-options button:focus-visible":
      {
        outline: `2px solid ${HueBlue700}`,
        outlineOffset: "2px",
      },
    "& .fb-agent-picker svg": {
      flex: "0 0 auto",
      transform: "rotate(0deg)",
      transition: "transform 150ms ease",
    },
    '& .fb-agent-picker[aria-expanded="true"] svg': {
      transform: "rotate(180deg)",
    },
    "& .fb-agent-options": {
      border: `1px solid ${HueNeutral200}`,
      borderRadius: BorderRadiusMain,
      display: "flex",
      flexDirection: "column",
      maxBlockSize: "13rem",
      overflowY: "auto",
      padding: Spacing1,
    },
    '& .fb-agent-options [role="listbox"]': {
      display: "flex",
      flexDirection: "column",
      inlineSize: "100%",
    },
    "& .fb-agent-search": {
      border: `1px solid ${HueNeutral200}`,
      borderRadius: BorderRadiusMain,
      font: "inherit",
      marginBlockEnd: Spacing1,
      minBlockSize: "40px",
      padding: `${Spacing2} ${Spacing3}`,
    },
    "& .fb-agent-search:focus-visible": {
      outline: `2px solid ${HueBlue700}`,
      outlineOffset: "1px",
    },
    "& .fb-actual-agent": {
      backgroundColor: HueNeutral200,
      borderRadius: BorderRadiusMain,
      display: "flex",
      flexDirection: "column",
      gap: Spacing1,
      padding: `${Spacing2} ${Spacing3}`,
    },
    "& .fb-agent-empty, & .fb-agent-error": {
      color: HueNeutral700,
      padding: Spacing2,
    },
    "& .fb-agent-options button": {
      background: "white",
      border: 0,
      borderRadius: BorderRadiusMain,
      color: HueNeutral700,
      cursor: "pointer",
      display: "block",
      font: "inherit",
      inlineSize: "100%",
      padding: `${Spacing2} ${Spacing3}`,
      textAlign: "left",
      whiteSpace: "normal",
    },
    '& .fb-agent-options button:hover, & .fb-agent-options button[aria-selected="true"]':
      {
        backgroundColor: HueBlue50,
        color: HueBlue700,
      },
  } as SxProps<Theme>,
  option: {
    padding: `${Spacing2} ${Spacing3}`,
    borderRadius: BorderRadiusMain,
    border: `1px solid ${HueNeutral200}`,
    background: "none",
    cursor: "pointer",
    textAlign: "left",
    fontSize: "0.875rem",
    color: HueNeutral700,
    "&.selected": {
      backgroundColor: HueBlue50,
      borderColor: HueBlue700,
      color: HueBlue700,
    },
    "&:hover:not(.selected)": {
      backgroundColor: HueNeutral200,
    },
  } as SxProps<Theme>,
  textarea: {
    width: "100%",
    borderRadius: BorderRadiusMain,
    border: `1px solid ${HueNeutral200}`,
    padding: Spacing2,
    fontSize: "0.875rem",
    fontFamily: "inherit",
    resize: "vertical",
    minHeight: "72px",
    boxSizing: "border-box",
    "&:focus": {
      outline: `2px solid ${HueBlue700}`,
      borderColor: "transparent",
    },
  } as SxProps<Theme>,
};

// Keyframe animations + hover classes for the thumb buttons.
// color/opacity intentionally omitted from buttonStyles.thumb so these
// CSS classes can control them without competing with inline specificity.
export const thumbAnimationCss = `
  @keyframes fb-option-in {
    from { opacity: 0; }
    to   { opacity: 1; }
  }
  .fb-option {
    opacity: 0;
    animation: fb-option-in 0.3s ease both;
  }
  .fb-option:not(:disabled):hover {
    transform: translateX(3px);
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.07);
  }
  .fb-option:not(:disabled):active {
    transform: scale(0.975);
    transition-duration: 0.07s !important;
    box-shadow: none;
  }
  .fb-comment::placeholder {
    color: ${HueNeutral700};
    opacity: 1;
  }
  .fb-close:hover {
    background-color: ${HueNeutral200} !important;
  }
  .fb-close:focus-visible {
    outline: 2px solid ${HueBlue700};
    outline-offset: 2px;
  }
  .fb-close .MuiSvgIcon-root {
    height: 16px;
    width: 16px;
  }
  @media (prefers-reduced-motion: reduce) {
    .fb-option {
      opacity: 1;
      animation: none;
      transition: none;
    }
    .fb-option:not(:disabled):hover,
    .fb-option:not(:disabled):active {
      transform: none;
    }
  }
  @media (max-width: 600px) {
    .fb-send {
      margin-inline-end: 48px;
    }
  }
  .fb-thumb-up {
    background: none;
    color: ${HueNeutral500};
    opacity: 0.6;
    transition: color 0.15s ease, opacity 0.15s ease, background-color 0.15s ease;
  }
  .fb-thumb-down {
    background: none;
    color: ${HueNeutral500};
    opacity: 0.6;
    transition: color 0.15s ease, opacity 0.15s ease, background-color 0.15s ease;
  }
  .fb-thumb-up .MuiSvgIcon-root,
  .fb-thumb-down .MuiSvgIcon-root {
    width: 16px;
    height: 16px;
    font-size: 16px;
  }
  .fb-thumb-up:hover:not(:disabled) {
    color: ${HueBlue700};
    opacity: 1;
    background-color: ${HueNeutral200};
  }
  .fb-thumb-down:hover:not(:disabled) {
    color: ${HueBlue700};
    opacity: 1;
    background-color: ${HueNeutral200};
  }
  .fb-copy {
    background: none;
    color: ${HueNeutral500};
    opacity: 0.6;
    transition: color 0.15s ease, opacity 0.15s ease, background-color 0.15s ease;
  }
  .fb-copy:hover:not(:disabled) {
    color: ${HueBlue700};
    opacity: 1;
    background-color: ${HueNeutral200};
  }
  .fb-copy .MuiSvgIcon-root {
    width: 16px;
    height: 16px;
    font-size: 16px;
  }
`;

// Plain CSS objects for native <button> and <textarea> elements
export const buttonStyles: Record<string, React.CSSProperties> = {
  closeButton: {
    alignItems: "center",
    background: "none",
    border: 0,
    borderRadius: BorderRadiusMain,
    color: HueNeutral700,
    cursor: "pointer",
    display: "inline-flex",
    height: "32px",
    justifyContent: "center",
    padding: 0,
    width: "32px",
  },
  textAction: {
    background: "none",
    border: 0,
    color: HueBlue700,
    cursor: "pointer",
    font: "inherit",
    fontWeight: 600,
    padding: "6px 8px",
  },
  thumb: {
    border: "none",
    cursor: "pointer",
    padding: "6px",
    borderRadius: "50%",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    boxSizing: "border-box",
    height: "28px",
    flex: "0 0 28px",
    lineHeight: 0,
    width: "28px",
    // background, color, and opacity are intentionally absent — thumbAnimationCss
    // classes own these so :hover can override them without !important.
  },
  thumbSelected: {
    color: HueBlue700,
    opacity: 1,
    backgroundColor: HueBlue50,
    border: `1px solid ${HueBlue700}`,
  },
  option: {
    padding: "14px 18px",
    borderRadius: "10px",
    border: `1px solid ${HueNeutral200}`,
    backgroundColor: "white",
    cursor: "pointer",
    textAlign: "left",
    fontSize: "0.9375rem",
    fontWeight: 500,
    color: "#1a1a1a",
    width: "100%",
    transition:
      "transform 0.2s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.18s ease, border-color 0.15s ease, background-color 0.15s ease",
  },
  optionSelected: {
    backgroundColor: "white",
    border: `1.5px solid ${HueBlue700}`,
    color: HueBlue700,
    fontWeight: 400,
  },
  optionDisabled: {
    backgroundColor: HueNeutral200,
    color: HueNeutral500,
    cursor: "not-allowed",
    opacity: 0.7,
  },
  textarea: {
    width: "100%",
    borderRadius: "10px",
    border: `1px solid ${HueNeutral200}`,
    padding: "12px 14px",
    fontSize: "0.9375rem",
    fontFamily: "inherit",
    resize: "vertical",
    minHeight: "80px",
    boxSizing: "border-box" as const,
    backgroundColor: "#f8f9fa",
    color: HueNeutral700,
  },
  sendButton: {
    alignSelf: "flex-end",
    padding: `${Spacing2} ${Spacing4}`,
    backgroundColor: HueBlue700,
    color: "white",
    border: "none",
    borderRadius: BorderRadiusMain,
    cursor: "pointer",
    fontSize: "0.875rem",
    fontWeight: 600,
  },
  sendButtonDisabled: {
    backgroundColor: HueNeutral200,
    color: HueNeutral500,
    cursor: "not-allowed",
  },
};
