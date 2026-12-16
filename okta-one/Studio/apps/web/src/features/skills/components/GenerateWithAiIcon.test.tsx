import { render, screen } from "@testing-library/react";
import {
  Box,
  IconWithTooltip,
  Link,
  OdysseyProvider,
} from "@okta/odyssey-react-mui";
import { TypographySizeBody } from "@okta/odyssey-design-tokens";
import { GenerateWithAiIcon } from "./GenerateWithAiIcon";
import { generateWithAiRowStyles } from "./generate-with-ai.styles";

describe("GenerateWithAiIcon", () => {
  it.each(["direct", "wrapped"])(
    "centers the link and %s info tooltip on the same row",
    (variant) => {
      const tooltip = (
        <IconWithTooltip
          placement="top"
          tooltipText="AI generation guidance"
        />
      );
      render(
        <OdysseyProvider>
          <Box sx={generateWithAiRowStyles}>
            <Link
              href="#generate"
              icon={<GenerateWithAiIcon />}
            >
              Generate with AI
            </Link>
            {variant === "wrapped" ? <span>{tooltip}</span> : tooltip}
          </Box>
        </OdysseyProvider>,
      );
      const link = screen.getByRole("link", { name: "Generate with AI" });
      const info = screen.getByRole("img", { name: "AI generation guidance" });
      expect(link.parentElement).toHaveStyle({
        display: "flex",
        alignItems: "center",
      });
      expect(link).toHaveStyle({
        display: "inline-flex",
        alignItems: "center",
      });
      expect(link.querySelector(".lucide-sparkle")?.parentElement).toHaveStyle({
        display: "flex",
        alignItems: "center",
      });
      expect(variant === "wrapped" ? info.parentElement : info).toHaveStyle({
        display: "inline-flex",
        alignItems: "center",
      });
      expect(info).toHaveAttribute("tabindex", "0");
    },
  );

  it("renders a filled, fixed-size decorative sparkle before the link label", () => {
    render(
      <OdysseyProvider>
        <Link
          href="#generate"
          icon={<GenerateWithAiIcon />}
        >
          Generate with AI
        </Link>
      </OdysseyProvider>,
    );
    const link = screen.getByRole("link", { name: "Generate with AI" });
    const icon = link.firstElementChild?.querySelector("svg");
    expect(icon).toHaveClass("lucide-sparkle");
    expect(icon).toHaveAttribute("aria-hidden", "true");
    expect(icon).toHaveAttribute("focusable", "false");
    expect(icon).toHaveStyle({ fill: "currentColor", strokeWidth: "0" });
    expect(icon?.parentElement).toHaveStyle({
      inlineSize: TypographySizeBody,
      blockSize: TypographySizeBody,
      flexShrink: "0",
    });
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
});
