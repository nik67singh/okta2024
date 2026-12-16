import { fireEvent, render, screen } from "@testing-library/react";
import { useClientNavigation } from "./useClientNavigation";

const mockPush = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ push: mockPush }) }));
function Example({
  href = "/datasets",
  target,
  disabled = false,
}: {
  href?: string;
  target?: string;
  disabled?: boolean;
}) {
  const navigate = useClientNavigation();
  return (
    <a
      href={href}
      target={target}
      aria-disabled={disabled}
      onClick={navigate}
    >
      Navigate
    </a>
  );
}
beforeEach(() => mockPush.mockClear());
it("uses the client router for an ordinary internal click", () => {
  render(<Example />);
  fireEvent.click(screen.getByRole("link"));
  expect(mockPush).toHaveBeenCalledWith("/datasets");
});
it.each([
  { ctrlKey: true },
  { metaKey: true },
  { shiftKey: true },
  { altKey: true },
  { button: 1 },
])("preserves native modified clicks %j", (event) => {
  render(<Example />);
  fireEvent.click(screen.getByRole("link"), event);
  expect(mockPush).not.toHaveBeenCalled();
});
it.each([
  { target: "_blank" },
  { href: "https://example.com" },
  { href: "//example.com" },
  { disabled: true },
])("does not route externally, in a new tab, or when disabled: %j", (props) => {
  render(<Example {...props} />);
  fireEvent.click(screen.getByRole("link"));
  expect(mockPush).not.toHaveBeenCalled();
});
