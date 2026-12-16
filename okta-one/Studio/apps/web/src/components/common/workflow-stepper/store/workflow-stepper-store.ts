import { createStore } from "zustand/vanilla";
import type {
  WorkflowMode,
  WorkflowStepError,
  WorkflowStepState,
} from "../types";

export type WorkflowStepperStore<TData> = {
  activeStepIndex: number;
  data: TData;
  mode: WorkflowMode;
  stepStates: Record<string, WorkflowStepState>;
  completeStep: (id: string) => void;
  setActiveStepIndex: (index: number) => void;
  setStepError: (id: string, error: WorkflowStepError | undefined) => void;
  setStepLoading: (id: string, isLoading: boolean) => void;
  updateData: (update: Partial<TData> | ((data: TData) => TData)) => void;
};

export function createWorkflowStepperStore<TData>(
  initialData: TData,
  mode: WorkflowMode = "create",
) {
  return createStore<WorkflowStepperStore<TData>>()((set) => ({
    activeStepIndex: 0,
    data: initialData,
    mode,
    stepStates: {},
    completeStep: (id) =>
      set((state) => ({
        stepStates: { ...state.stepStates, [id]: { status: "complete" } },
      })),
    setActiveStepIndex: (activeStepIndex) => set({ activeStepIndex }),
    setStepError: (id, error) =>
      set((state) => ({
        stepStates: {
          ...state.stepStates,
          [id]: error ? { error, status: "error" } : { status: "idle" },
        },
      })),
    setStepLoading: (id, isLoading) =>
      set((state) => {
        const current = state.stepStates[id];
        return {
          stepStates: {
            ...state.stepStates,
            [id]: isLoading
              ? { status: "loading" }
              : current?.status === "complete" || current?.status === "error"
                ? current
                : { status: "idle" },
          },
        };
      }),
    updateData: (update) =>
      set((state) => ({
        data:
          typeof update === "function"
            ? update(state.data)
            : { ...state.data, ...update },
      })),
  }));
}
