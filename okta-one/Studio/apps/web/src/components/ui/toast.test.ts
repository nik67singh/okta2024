const mockToast = Object.assign(jest.fn(), {
  custom: jest.fn(),
  error: jest.fn(),
  info: jest.fn(),
  success: jest.fn(),
  warning: jest.fn(),
});

jest.mock("sonner", () => ({ toast: mockToast }));

import { toast } from "./toast";

describe("toast timing policy", () => {
  it("times success and informational messages by purpose", () => {
    toast.success("Saved");
    toast.info("Working");

    expect(mockToast.success).toHaveBeenCalledWith("Saved", {
      duration: 5_000,
    });
    expect(mockToast.info).toHaveBeenCalledWith("Working", {
      duration: 8_000,
    });
  });

  it("keeps warnings, errors, and actionable messages visible", () => {
    const action = { label: "Retry", onClick: jest.fn() };

    toast.warning("Check input");
    toast.error("Request failed");
    toast.success("Saved", { action });

    expect(mockToast.warning).toHaveBeenCalledWith("Check input", {
      closeButton: true,
      duration: Infinity,
    });
    expect(mockToast.error).toHaveBeenCalledWith("Request failed", {
      closeButton: true,
      duration: Infinity,
    });
    expect(mockToast.success).toHaveBeenLastCalledWith("Saved", {
      action,
      duration: Infinity,
    });
  });
});
