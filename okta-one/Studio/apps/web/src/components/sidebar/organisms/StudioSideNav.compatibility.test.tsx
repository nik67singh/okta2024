import { StrictMode, useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { SideNav } from "@okta/odyssey-react-mui/ui-shell";

const items = [{ id: "datasets", label: "Datasets", href: "/datasets" }];
const resizeObserverDescriptor = Object.getOwnPropertyDescriptor(
  globalThis,
  "ResizeObserver",
);
const intersectionObserverDescriptor = Object.getOwnPropertyDescriptor(
  globalThis,
  "IntersectionObserver",
);
beforeEach(() => {
  Object.defineProperty(globalThis, "IntersectionObserver", {
    configurable: true,
    value: jest.fn(() => ({
      observe: jest.fn(),
      unobserve: jest.fn(),
      disconnect: jest.fn(),
    })),
  });
  Object.defineProperty(globalThis, "ResizeObserver", {
    configurable: true,
    value: jest.fn(() => ({
      observe: jest.fn(),
      unobserve: jest.fn(),
      disconnect: jest.fn(),
    })),
  });
});
afterEach(() => {
  if (intersectionObserverDescriptor)
    Object.defineProperty(
      globalThis,
      "IntersectionObserver",
      intersectionObserverDescriptor,
    );
  else Reflect.deleteProperty(globalThis, "IntersectionObserver");
  if (resizeObserverDescriptor)
    Object.defineProperty(
      globalThis,
      "ResizeObserver",
      resizeObserverDescriptor,
    );
  else Reflect.deleteProperty(globalThis, "ResizeObserver");
});

it("supports controlled collapse with React 19 without render-phase updates or invalid inert", async () => {
  const user = userEvent.setup();
  const originalError = console.error;
  const errors: string[] = [];
  const spy = jest.spyOn(console, "error").mockImplementation((...args) => {
    errors.push(args.map(String).join(" "));
    originalError(...args);
  });
  const collapsed = jest.fn();
  const expanded = jest.fn();
  function ControlledSideNav() {
    const [isCollapsed, setIsCollapsed] = useState(false);
    return (
      <SideNav
        isCollapsible
        isCollapsed={isCollapsed}
        sideNavItems={items}
        onCollapse={() => {
          collapsed();
          setIsCollapsed(true);
        }}
        onExpand={() => {
          expanded();
          setIsCollapsed(false);
        }}
      />
    );
  }
  try {
    const { container } = render(
      <StrictMode>
        <OdysseyProvider>
          <ControlledSideNav />
        </OdysseyProvider>
      </StrictMode>,
    );
    await user.click(screen.getByRole("button", { name: "Close navigation" }));
    expect(
      screen.getByRole("button", { name: "Open navigation" }),
    ).toHaveAttribute("aria-expanded", "false");
    expect(
      container.querySelector('[data-se="collapsible-region"]'),
    ).toHaveAttribute("inert");
    expect(collapsed).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Open navigation" }));
    expect(
      container.querySelector('[data-se="collapsible-region"]'),
    ).not.toHaveAttribute("inert");
    expect(expanded).toHaveBeenCalledTimes(1);
    await user.keyboard("{Enter}");
    expect(collapsed).toHaveBeenCalledTimes(2);
    expect(
      errors.filter((message) =>
        /Cannot update a component|boolean attribute|inert/.test(message),
      ),
    ).toEqual([]);
  } catch (error) {
    if (error instanceof AggregateError) throw error.errors[0];
    throw error;
  } finally {
    spy.mockRestore();
  }
});
