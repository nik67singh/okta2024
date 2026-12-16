import { renderHook } from "@testing-library/react";
import { useThreadActions } from "./useThreadActions";

function setup(streamOverrides: Record<string, unknown> = {}) {
  const stream = {
    submit: jest.fn(),
    messages: [],
    threadId: "thread-1",
    interrupt: undefined,
    ...streamOverrides,
  };
  const { result } = renderHook(() =>
    useThreadActions({
      sourceId: "agent-1",
      deploymentId: "eks-langgraph",
      threadId: "thread-1",
      contentBlocks: [],
      setContentBlocks: jest.fn(),
      setHasInput: jest.fn(),
      isLoading: false,
      session: { accessToken: "token-123" },
      stream,
    }),
  );
  return { result, stream };
}

describe("useThreadActions — HITL resume", () => {
  it("resumes a plain decision as {message: decision}, matching the agent's transport-agnostic resume parsing", () => {
    const { result, stream } = setup();

    result.current.handleHitlDecision("approve");

    expect(stream.submit).toHaveBeenCalledTimes(1);
    const [values, options] = stream.submit.mock.calls[0];
    expect(values).toBeUndefined();
    expect(options.command).toEqual({ resume: { message: "approve" } });
  });

  it("includes the pending interrupt's tool_call_id on a decision resume, so the agent's is_answer_to check matches", () => {
    const { result, stream } = setup({
      interrupt: { value: { type: "tool_approval", tool_call_id: "call-42" } },
    });

    result.current.handleHitlDecision("reject");

    const [, options] = stream.submit.mock.calls[0];
    expect(options.command).toEqual({
      resume: { message: "reject", tool_call_id: "call-42" },
    });
  });

  it("resumes a form submission as {form_values}, optionally with the action value", () => {
    const { result, stream } = setup();

    result.current.handleHitlFormSubmit(
      { environment: "prod" },
      "**Submitted summary**\n\n- **Environment:** prod",
      "submit",
    );

    const [, options] = stream.submit.mock.calls[0];
    expect(options.command).toEqual({
      resume: { form_values: { environment: "prod" }, action: "submit" },
    });
  });

  it("omits the action key when the form submission has no explicit action value", () => {
    const { result, stream } = setup();

    result.current.handleHitlFormSubmit(
      { environment: "prod" },
      "summary text",
    );

    const [, options] = stream.submit.mock.calls[0];
    expect(options.command).toEqual({
      resume: { form_values: { environment: "prod" } },
    });
  });

  it("includes the pending interrupt's tool_call_id on a form submission resume", () => {
    const { result, stream } = setup({
      interrupt: { value: { type: "ask_user", tool_call_id: "call-7" } },
    });

    result.current.handleHitlFormSubmit({ answer: "yes" }, "summary", "submit");

    const [, options] = stream.submit.mock.calls[0];
    expect(options.command).toEqual({
      resume: {
        form_values: { answer: "yes" },
        action: "submit",
        tool_call_id: "call-7",
      },
    });
  });

  // BTGAI-3847: the stream's own client already carries the access token as a
  // real Authorization header (see FGAStream.tsx's defaultHeaders) — a copy in
  // configurable/metadata would leak into LangSmith trace/run metadata instead.
  it("never puts the access token in configurable or metadata on a resume", () => {
    const { result, stream } = setup();

    result.current.handleHitlDecision("approve");

    const [, options] = stream.submit.mock.calls[0];
    expect(options.config?.configurable).not.toHaveProperty(
      "okta_access_token",
    );
    expect(options.metadata).toBeUndefined();
  });

  it("does not resume when there is no sourceId", () => {
    const stream = { submit: jest.fn(), messages: [], threadId: "thread-1" };
    const { result } = renderHook(() =>
      useThreadActions({
        sourceId: null,
        deploymentId: "eks-langgraph",
        threadId: "thread-1",
        contentBlocks: [],
        setContentBlocks: jest.fn(),
        setHasInput: jest.fn(),
        isLoading: false,
        session: { accessToken: "token-123" },
        stream,
      }),
    );

    result.current.handleHitlDecision("approve");

    expect(stream.submit).not.toHaveBeenCalled();
  });
});
