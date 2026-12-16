import { Box } from "@okta/odyssey-react-mui";
import { Sparkle } from "lucide-react";
import { generateWithAiIconStyles } from "./generate-with-ai.styles";

export function GenerateWithAiIcon() {
  return (
    <Box
      component="span"
      sx={generateWithAiIconStyles}
    >
      <Sparkle
        aria-hidden="true"
        focusable="false"
      />
    </Box>
  );
}
