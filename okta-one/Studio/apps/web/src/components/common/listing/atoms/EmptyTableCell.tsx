import { Box } from "@okta/odyssey-react-mui";

export function EmptyTableCell({ placeholder }: { placeholder: string }) {
  return <Box sx={{ textAlign: "center", width: "100%" }}>{placeholder}</Box>;
}
