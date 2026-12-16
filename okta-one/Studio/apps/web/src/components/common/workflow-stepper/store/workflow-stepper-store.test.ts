import { createWorkflowStepperStore } from "./workflow-stepper-store";

describe("createWorkflowStepperStore", () => {
  it("tracks data, completion, loading, and errors per step", () => {
    const store = createWorkflowStepperStore({ name: "Draft" });

    store.getState().updateData({ name: "Ready" });
    store.getState().completeStep("profile");
    store.getState().setStepLoading("collections", true);
    store
      .getState()
      .setStepError("collections", { message: "Unable to load collections" });
    store.getState().setStepLoading("collections", false);
    store.getState().setActiveStepIndex(2);

    expect(store.getState()).toMatchObject({
      activeStepIndex: 2,
      data: { name: "Ready" },
      stepStates: {
        collections: {
          error: { message: "Unable to load collections" },
          status: "error",
        },
        profile: { status: "complete" },
      },
    });
  });

  it("retains the workflow mode for create and edit flows", () => {
    const createStore = createWorkflowStepperStore({ name: "New" });
    const editStore = createWorkflowStepperStore({ name: "Existing" }, "edit");

    expect(createStore.getState().mode).toBe("create");
    expect(editStore.getState().mode).toBe("edit");
  });

  it("supports functional data updates and clearing an error", () => {
    const store = createWorkflowStepperStore({ selected: ["first"] });

    store
      .getState()
      .updateData((data) => ({ selected: [...data.selected, "second"] }));
    store.getState().setStepError("tools", { message: "Try again" });
    store.getState().setStepError("tools", undefined);

    expect(store.getState().data.selected).toEqual(["first", "second"]);
    expect(store.getState().stepStates.tools).toEqual({ status: "idle" });
  });

  it("preserves a completed step when loading ends", () => {
    const store = createWorkflowStepperStore({ name: "Draft" });

    store.getState().setStepLoading("profile", true);
    store.getState().completeStep("profile");
    store.getState().setStepLoading("profile", false);

    expect(store.getState().stepStates.profile).toEqual({
      status: "complete",
    });
  });
});
