import { useState } from "react";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { apiClient, type UtteranceResponse } from "@/lib/apiClient";
import type { ExpertAgentDraft } from "../create-expert-agent-new/types";
import { formatDate } from "../../format-date";
import { EditUtterancesStep } from "./EditUtterancesStep";
import { useCollisionCheck } from "./use-collision-check";
import type { UtteranceCollisionMatches } from "./collision-matches";

jest.mock("@/providers/Auth", () => ({
  useAuthContext: () => ({ user: { email: "current.user@okta.com" } }),
}));
jest.mock("next-navigation-guard", () => ({
  useNavigationGuard: () => ({
    active: false,
    accept: jest.fn(),
    reject: jest.fn(),
  }),
}));
jest.mock("sonner", () => ({ toast: jest.fn() }));
jest.mock("@/lib/apiClient", () => {
  const { useState, useCallback } =
    jest.requireActual<typeof import("react")>("react");
  const generateUtterances = jest.fn();
  return {
    StudioApiError: jest.requireActual("@/lib/studioApi/studioFetch")
      .StudioApiError,
    apiClient: {
      skills: {
        checkCollisions: jest.fn(),
        updateUtterance: jest.fn(),
        deleteUtterance: jest.fn(),
        bulkDeleteUtterances: jest.fn(),
        generateUtterances,
        useGenerateUtterances: () => {
          const [isPending, setIsPending] = useState(false);
          const generate = useCallback(
            async (
              body: Parameters<typeof apiClient.skills.generateUtterances>[0],
            ) => {
              setIsPending(true);
              try {
                return await generateUtterances(body);
              } finally {
                setIsPending(false);
              }
            },
            [],
          );
          return { isPending, generateUtterances: generate };
        },
      },
    },
  };
});
jest.mock("@okta/odyssey-react-mui/labs", () => ({
  ...jest.requireActual("@okta/odyssey-react-mui/labs"),
  DataFilters: ({
    additionalActions,
  }: {
    additionalActions: React.ReactNode;
  }) => additionalActions,
}));

let emotionRootElement: HTMLDivElement;

beforeEach(() => {
  emotionRootElement = document.createElement("div");
  document.body.append(emotionRootElement);
  jest
    .mocked(apiClient.skills.updateUtterance)
    .mockImplementation(async ({ utteranceId, body }) => ({
      utterance_id: utteranceId,
      utterance_text: body.utterance_text,
    }));
});

afterEach(() => {
  cleanup();
  jest.restoreAllMocks();
  emotionRootElement.remove();
});

function Harness() {
  const [data, setData] = useState<ExpertAgentDraft>({
    categoryId: "category",
    description: "IT support",
    owners: [],
    selectedCollectionId: "",
    selectedToolIds: [],
    skillName: "IT agent",
    systemInstruction: "Help employees",
    utterances: ["Reset my password"],
  });
  const [persistedUtterances, setPersistedUtterances] = useState<
    UtteranceResponse[]
  >([{ utterance_id: "utterance-1", utterance_text: "Reset my password" }]);
  const { matches, setMatches, setHasChecked, isChecking, check, error } =
    useCollisionCheck("skill-1");
  const context: WorkflowStepContext<ExpertAgentDraft> = {
    data,
    mode: "edit",
    updateData: (update) =>
      setData((current) =>
        typeof update === "function"
          ? update(current)
          : { ...current, ...update },
      ),
    clearStepError: jest.fn(),
    goToStep: jest.fn(),
    markStepComplete: jest.fn(),
    setStepError: jest.fn(),
    setStepLoading: jest.fn(),
  };

  return (
    <OdysseyProvider emotionRootElement={emotionRootElement}>
      <EditUtterancesStep
        isChecking={isChecking}
        collisionError={error}
        onCheckCollisions={check}
        collisionMatches={matches}
        onCollisionMatchesChange={setMatches}
        onCollisionCheckChange={setHasChecked}
        context={context}
        persistedUtterances={persistedUtterances}
        onUtterancesDeleted={(deleted) =>
          setPersistedUtterances((current) =>
            current.filter(
              (utterance) =>
                !deleted.some(
                  (item) => item.utterance_id === utterance.utterance_id,
                ),
            ),
          )
        }
        onUtteranceSaved={(saved) =>
          setPersistedUtterances((current) =>
            current.map((utterance) =>
              utterance.utterance_id === saved.utterance_id ? saved : utterance,
            ),
          )
        }
        skillId="agent-id"
      />
    </OdysseyProvider>
  );
}

it("confirms and saves an edited utterance through the API", async () => {
  render(<Harness />);
  const row = () =>
    within(
      screen.getByTestId("edit-utterances-table").querySelector("tbody tr")!,
    );

  fireEvent.click(
    await waitFor(() => row().getByRole("button", { name: "Edit" })),
  );
  const confirmation = screen.getByRole("dialog", {
    name: "Updating the utterance",
  });
  expect(row().queryByRole("textbox")).not.toBeInTheDocument();
  fireEvent.click(
    within(confirmation).getByRole("button", { name: "Update utterance" }),
  );

  const input = await waitFor(() => row().getByRole("textbox"));
  fireEvent.change(input, { target: { value: "Reset my laptop password" } });
  fireEvent.click(row().getByRole("button", { name: "Save" }));

  expect(apiClient.skills.updateUtterance).toHaveBeenCalledWith({
    skillId: "agent-id",
    utteranceId: "utterance-1",
    body: { utterance_text: "Reset my laptop password" },
  });
  expect(
    await screen.findByText("Reset my laptop password"),
  ).toBeInTheDocument();
  expect(
    await screen.findByRole("region", {
      name: "Utterance updated successfully.",
    }),
  ).toBeInTheDocument();
});

describe("Last modified on for unsaved utterances", () => {
  const addedAt = "2026-03-04T15:30:00.000Z";
  const editedAt = "2026-03-04T17:45:00.000Z";

  beforeEach(() => {
    jest.mocked(apiClient.skills.updateUtterance).mockClear();
    // Only the clock is pinned; advanceTimers keeps waitFor and async work running.
    jest.useFakeTimers({ advanceTimers: true, now: new Date(addedAt) });
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  const firstRow = () =>
    within(
      screen.getByTestId("edit-utterances-table").querySelector("tbody tr")!,
    );

  async function addDraftUtterance(text: string) {
    fireEvent.change(await screen.findByTestId("edit-utterances-input"), {
      target: { value: text },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    await screen.findByText(text);
  }

  it("shows the current datetime for a newly added utterance", async () => {
    render(<Harness />);

    await addDraftUtterance("Unlock my account");

    expect(firstRow().getByText("Unlock my account")).toBeInTheDocument();
    expect(firstRow().getByText(formatDate(addedAt, ""))).toBeInTheDocument();
  });

  it("refreshes the datetime when an unsaved utterance is edited", async () => {
    render(<Harness />);
    await addDraftUtterance("Unlock my account");

    jest.setSystemTime(new Date(editedAt));
    fireEvent.click(firstRow().getByRole("button", { name: "Edit" }));
    fireEvent.click(
      within(
        screen.getByRole("dialog", { name: "Updating the utterance" }),
      ).getByRole("button", { name: "Update utterance" }),
    );
    fireEvent.change(await waitFor(() => firstRow().getByRole("textbox")), {
      target: { value: "Unlock my laptop account" },
    });
    fireEvent.click(firstRow().getByRole("button", { name: "Save" }));

    expect(
      await screen.findByText("Unlock my laptop account"),
    ).toBeInTheDocument();
    expect(apiClient.skills.updateUtterance).not.toHaveBeenCalled();
    expect(firstRow().getByText(formatDate(editedAt, ""))).toBeInTheDocument();
    expect(
      firstRow().queryByText(formatDate(addedAt, "")),
    ).not.toBeInTheDocument();
  });
});

describe("Revealing collision details from the check toast", () => {
  function RevealHarness({
    isRevealRequested,
  }: {
    isRevealRequested: boolean;
  }) {
    const [data, setData] = useState<ExpertAgentDraft>({
      categoryId: "category",
      description: "IT support",
      owners: [],
      selectedCollectionId: "",
      selectedToolIds: [],
      skillName: "IT agent",
      systemInstruction: "Help employees",
      utterances: ["Order a laptop", "Reset my password"],
    });
    const [matches, setMatches] = useState<UtteranceCollisionMatches>({
      "order a laptop": [],
      "reset my password": [
        {
          utterance_text: "Reset my password",
          matched_skill_id: "other-skill",
          matched_skill_name: "Other agent",
          matched_utterance_text: "Reset password",
          similarity: 0.9,
        },
      ],
    });
    const context: WorkflowStepContext<ExpertAgentDraft> = {
      data,
      mode: "edit",
      updateData: (update) =>
        setData((current) =>
          typeof update === "function"
            ? update(current)
            : { ...current, ...update },
        ),
      clearStepError: jest.fn(),
      goToStep: jest.fn(),
      markStepComplete: jest.fn(),
      setStepError: jest.fn(),
      setStepLoading: jest.fn(),
    };

    return (
      <OdysseyProvider emotionRootElement={emotionRootElement}>
        <EditUtterancesStep
          isChecking={false}
          onCheckCollisions={jest.fn()}
          collisionMatches={matches}
          isCollisionRevealRequested={isRevealRequested}
          onCollisionRevealHandled={onRevealHandled}
          onCollisionMatchesChange={setMatches}
          onCollisionCheckChange={jest.fn()}
          context={context}
          persistedUtterances={[]}
          onUtterancesDeleted={jest.fn()}
          onUtteranceSaved={jest.fn()}
          skillId="agent-id"
        />
      </OdysseyProvider>
    );
  }

  const onRevealHandled = jest.fn();

  const originalMatchMedia = window.matchMedia;
  const originalScrollIntoView = Element.prototype.scrollIntoView;

  beforeEach(() => {
    onRevealHandled.mockReset();
    window.matchMedia = jest.fn().mockImplementation((query: string) => ({
      matches: query.includes("prefers-reduced-motion"),
      media: query,
      addEventListener: jest.fn(),
      removeEventListener: jest.fn(),
    }));
    Element.prototype.scrollIntoView = jest.fn();
  });

  afterEach(() => {
    window.matchMedia = originalMatchMedia;
    Element.prototype.scrollIntoView = originalScrollIntoView;
  });

  it("expands the highest collision when details are requested", async () => {
    const { rerender } = render(<RevealHarness isRevealRequested={false} />);
    await screen.findByText("Reset my password");
    expect(screen.queryByText(/Other agent/)).not.toBeInTheDocument();

    rerender(<RevealHarness isRevealRequested />);

    expect(await screen.findByText(/Other agent/)).toBeInTheDocument();
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled();
    expect(onRevealHandled).toHaveBeenCalledTimes(1);
  });

  it("expands the collision while its row is being edited", async () => {
    const { rerender } = render(<RevealHarness isRevealRequested={false} />);
    fireEvent.doubleClick(await screen.findByText("Reset my password"));
    fireEvent.click(
      within(
        screen.getByRole("dialog", { name: "Updating the utterance" }),
      ).getByRole("button", { name: "Update utterance" }),
    );
    await screen.findByRole("textbox", {
      name: /Reset my password/,
    });

    rerender(<RevealHarness isRevealRequested />);

    expect(await screen.findByText(/Other agent/)).toBeInTheDocument();
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled();
    expect(onRevealHandled).toHaveBeenCalledTimes(1);
  });
});
