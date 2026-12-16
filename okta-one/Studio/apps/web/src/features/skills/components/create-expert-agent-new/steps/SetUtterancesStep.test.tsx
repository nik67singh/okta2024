import { useState } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import type { ExpertAgentDraft } from "../types";
import { MAX_EXPERT_AGENT_UTTERANCES } from "../constants";
import { SetUtterancesStep } from "./SetUtterancesStep";

jest.mock("sonner", () => ({ toast: jest.fn() }));

jest.mock("@/lib/apiClient", () => {
  const { useState: useReactState, useCallback } =
    jest.requireActual<typeof import("react")>("react");
  const generateUtterances = jest.fn();
  return {
    apiClient: {
      skills: {
        generateUtterances,
        useGenerateUtterances: () => {
          const [isPending, setIsPending] = useReactState(false);
          const generate = useCallback(
            async (body: unknown) => {
              setIsPending(true);
              try {
                return await generateUtterances(body);
              } finally {
                setIsPending(false);
              }
            },
            [setIsPending],
          );
          return { isPending, generateUtterances: generate };
        },
      },
    },
  };
});

function Harness({ utterances = [] }: { utterances?: string[] }) {
  const [data, setData] = useState<ExpertAgentDraft>({
    categoryId: "category",
    description: "IT support",
    owners: [],
    selectedCollectionId: "",
    selectedToolIds: [],
    skillName: "IT agent",
    systemInstruction: "Help employees",
    utterances,
  });
  const context: WorkflowStepContext<ExpertAgentDraft> = {
    data,
    mode: "create",
    updateData: (update) =>
      setData((current) =>
        typeof update === "function"
          ? { ...current, ...update(current) }
          : { ...current, ...update },
      ),
  } as WorkflowStepContext<ExpertAgentDraft>;
  return (
    <OdysseyProvider>
      <SetUtterancesStep context={context} />
    </OdysseyProvider>
  );
}

const atCap = () =>
  Array.from(
    { length: MAX_EXPERT_AGENT_UTTERANCES },
    (_, index) => `Seeded utterance ${index + 1}`,
  );

const input = () =>
  screen.getByPlaceholderText(
    "Type or paste utterances here. Separate multiple utterances with a new line",
  );

afterEach(cleanup);

describe("SetUtterancesStep utterance cap", () => {
  it("blocks the add and explains the cap when it would push past the limit", () => {
    render(<Harness utterances={atCap()} />);

    fireEvent.change(input(), { target: { value: "One utterance too many" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(
      screen.getByText(
        `Adding 1 utterances would exceed the limit of ${MAX_EXPERT_AGENT_UTTERANCES}. This coworker skill already has ${MAX_EXPERT_AGENT_UTTERANCES}. Remove some utterances and try again.`,
      ),
    ).toBeInTheDocument();
    // Nothing was added, and the rejected text stays put so the user can trim it.
    expect(input()).toHaveValue("One utterance too many");
    expect(
      screen.getByText(`Utterances (${MAX_EXPERT_AGENT_UTTERANCES})`),
    ).toBeInTheDocument();
  });

  it("rejects a whole over-limit paste rather than partially adding it", () => {
    render(<Harness utterances={atCap()} />);

    fireEvent.change(input(), {
      target: { value: ["Extra one", "Extra two", "Extra three"].join("\n") },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(
      screen.getByText(/Adding 3 utterances would exceed/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(`Utterances (${MAX_EXPERT_AGENT_UTTERANCES})`),
    ).toBeInTheDocument();
  });

  it("allows an add that lands exactly on the cap", () => {
    render(
      <Harness
        utterances={atCap().slice(0, MAX_EXPERT_AGENT_UTTERANCES - 1)}
      />,
    );

    fireEvent.change(input(), { target: { value: "The very last one" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(
      screen.queryByText(/would exceed the limit/),
    ).not.toBeInTheDocument();
    expect(input()).toHaveValue("");
    expect(
      screen.getByText(`Utterances (${MAX_EXPERT_AGENT_UTTERANCES})`),
    ).toBeInTheDocument();
  });

  it("clears the cap error once the user edits the input", () => {
    render(<Harness utterances={atCap()} />);

    fireEvent.change(input(), { target: { value: "Too many" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getByText(/would exceed the limit/)).toBeInTheDocument();

    fireEvent.change(input(), { target: { value: "Too many edited" } });
    expect(
      screen.queryByText(/would exceed the limit/),
    ).not.toBeInTheDocument();
  });
});
