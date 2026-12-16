import type { SxProps, Theme } from "@mui/material";

export const adminStyles = {
  changesList: { listStyle: "none", m: 0, p: 0 },
  hint: { color: "text.secondary", my: 2 },
  inlineForm: {
    alignItems: "flex-end",
    display: "flex",
    flexWrap: "wrap",
    gap: 2,
    my: 2,
  },
  // Odyssey gives Select/TextField a bottom margin but DatePicker none, which
  // staggers a bottom-aligned row; zero it so every control and button lines up.
  filterRow: {
    alignItems: "flex-end",
    display: "flex",
    flexWrap: "wrap",
    gap: 2,
    my: 2,
    "& .MuiFormControl-root": { marginBlockEnd: 0 },
  },
} satisfies Record<string, SxProps<Theme>>;
