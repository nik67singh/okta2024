/**
 * @jest-environment node
 */
import {
  mockCreateThread,
  mockDeleteThread,
  mockGetThreadInterrupt,
  mockGetThreadMessageHistory,
  mockGetThreadMetadata,
  mockListThreads,
  mockOpenRunStream,
  mockStreamRun,
} from './server';
import { HitlFormField } from '../types';

async function drain(stream: ReadableStream<Uint8Array>): Promise<string> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let out = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    out += decoder.decode(value);
  }
  return out;
}

async function drainResponse(res: Response): Promise<string> {
  expect(res.body).toBeTruthy();
  return drain(res.body!);
}

function extractThinkingLabels(sse: string): string[] {
  return sse
    .split("\n\n")
    .map((frame) =>
      frame
        .split("\n")
        .find((line) => line.startsWith("data: "))
        ?.slice(6),
    )
    .filter((data): data is string => Boolean(data))
    .flatMap((data) => {
      const payload = JSON.parse(data) as { ui?: ThinkingFrame[] };
      return (
        payload.ui?.flatMap((frame) =>
          (frame.props?.steps ?? []).map((step) => step.text),
        ) ?? []
      );
    })
    .filter((text): text is string => Boolean(text));
}

interface ThinkingFrame {
  props?: { steps?: { text?: string }[] };
}

describe("mock chat server", () => {
  it("creates a thread with a title derived from the prompt", () => {
    const { thread_id } = mockCreateThread("How do I reset my password please");
    expect(mockGetThreadMetadata(thread_id).title).toBe(
      "How do I reset my password",
    );
  });

  it('replies with a fallback "thanks for connecting" message and no pause for an unrecognized message', async () => {
    const { thread_id } = mockCreateThread("hello");
    await drain(mockStreamRun(thread_id, "What time is it?"));

    expect(mockGetThreadInterrupt(thread_id)).toBeNull();
    const { messages } = mockGetThreadMessageHistory(thread_id);
    expect(messages).toHaveLength(2);
    expect(messages[1].role).toBe("ai");
    expect(messages[1].content).toContain("Thanks for connecting!");
    expect(messages[1].content).toContain("My laptop screen is broken");
  });

  it("streams multiple thinking steps for a normal mock answer", async () => {
    const { thread_id } = mockCreateThread("hello");
    const sse = await drain(mockStreamRun(thread_id, "What time is it?"));

    expect(extractThinkingLabels(sse)).toEqual([
      "Reading your message",
      "Checking available mock scenarios",
      "Drafting a response",
    ]);
  });

  it.each([
    ["My laptop screen is broken", "tool_approval", "Create Hardware Incident"],
    ["When will my bonus be paid?", "tool_approval", "Annual corporate bonus"],
    ["I need to deploy to a new environment", "ask_user", "A few more details"],
    ["I have a question about my benefits", "ask_user", "A few more details"],
    [
      "I need to request equipment for a new hire",
      "ask_user",
      "Equipment request",
    ],
  ])(
    'pauses with the matching scenario for "%s"',
    async (
      message: string,
      expectedType: string,
      expectedTitle: string
    ) => {
      const { thread_id } = mockCreateThread("hello");
      await drain(mockStreamRun(thread_id, message));

      const interrupt = mockGetThreadInterrupt(thread_id);
      expect(interrupt?.type).toBe(expectedType);
      expect(interrupt?.form?.title).toBe(expectedTitle);
      expect(interrupt?.form?.actions?.length).toBeGreaterThan(0);
      // The pause happens instead of an answer.
      const { messages } = mockGetThreadMessageHistory(thread_id);
      expect(messages).toHaveLength(1);
      expect(messages[0].role).toBe("human");
    },
  );

  it("streams multiple thinking steps before a HITL form pause", async () => {
    const { thread_id } = mockCreateThread("hello");
    const sse = await drain(
      mockStreamRun(thread_id, "My laptop screen is broken"),
    );

    expect(extractThinkingLabels(sse)).toEqual([
      "Reviewing your request",
      "Preparing action details",
      "Waiting for your approval",
    ]);
  });

  it("the equipment scenario exercises every component_type not covered elsewhere", async () => {
    const { thread_id } = mockCreateThread("hello");
    await drain(
      mockStreamRun(thread_id, "onboarding equipment for a new hire"),
    );

    const fields = mockGetThreadInterrupt(thread_id)?.form?.fields ?? [];
    const types = fields.map((f: HitlFormField) => f.component_type);
    expect(types).toEqual(
      expect.arrayContaining([
        "info_banner",
        "lookup",
        "select",
        "multi_select",
        "toggle",
        "checkbox",
        "date_picker",
        "file_upload",
        "input_textarea",
      ]),
    );
  });

  it("matches case-insensitively and on a substring anywhere in the message", async () => {
    const { thread_id } = mockCreateThread("hello");
    await drain(mockStreamRun(thread_id, "Ugh, my LAPTOP screen just cracked"));
    expect(mockGetThreadInterrupt(thread_id)?.type).toBe("tool_approval");
  });

  it("resuming a clarification pause with form_values clears the interrupt and answers", async () => {
    const { thread_id } = mockCreateThread("hello");
    await drain(
      mockStreamRun(thread_id, "I need to deploy to a new environment"),
    );
    expect(mockGetThreadInterrupt(thread_id)).not.toBeNull();

    await drain(mockStreamRun(thread_id, "", { q1: "prod", q2: "us-east" }));

    expect(mockGetThreadInterrupt(thread_id)).toBeNull();
    const { messages } = mockGetThreadMessageHistory(thread_id);
    const resumeMessage = messages.at(-2);
    expect(resumeMessage).toMatchObject({ role: "human" });
    expect(resumeMessage?.content).toContain("prod");
    expect(messages.at(-1)?.role).toBe("ai");
  });

  it("preserves the frontend submitted summary message while accepting raw form_values", async () => {
    const { thread_id } = mockCreateThread("hello");
    await drain(
      mockStreamRun(thread_id, "I need to deploy to a new environment"),
    );

    const submittedSummary =
      "**Submitted summary**\n\n- **Which environment?:** prod\n- **Which region?:** US East";
    await drain(
      mockStreamRun(thread_id, submittedSummary, {
        q1: "prod",
        q2: "us-east",
      }),
    );

    const { messages } = mockGetThreadMessageHistory(thread_id);
    expect(messages.at(-2)).toMatchObject({
      role: "human",
      content: submittedSummary,
    });
  });

  it('resuming a tool_approval pause with "approve" gives a confirmation answer', async () => {
    const { thread_id } = mockCreateThread("hello");
    await drain(mockStreamRun(thread_id, "My laptop screen is broken"));
    expect(mockGetThreadInterrupt(thread_id)?.type).toBe("tool_approval");

    await drain(mockStreamRun(thread_id, "approve"));

    expect(mockGetThreadInterrupt(thread_id)).toBeNull();
    const { messages } = mockGetThreadMessageHistory(thread_id);
    expect(messages.at(-1)?.content).toContain("submitted");
  });

  it("resuming a tool_approval pause with a comment gives a rejection answer", async () => {
    const { thread_id } = mockCreateThread("hello");
    await drain(mockStreamRun(thread_id, "When will my bonus be paid?"));

    await drain(mockStreamRun(thread_id, "The category is wrong"));

    const { messages } = mockGetThreadMessageHistory(thread_id);
    expect(messages.at(-1)?.content).toContain("won't proceed");
  });

  it("a resume never immediately re-pauses even if the reply text matches a trigger", async () => {
    const { thread_id } = mockCreateThread("hello");
    await drain(
      mockStreamRun(thread_id, "I have a question about my benefits"),
    );
    // The resume text itself mentions "bonus", which would trigger a pause on
    // a fresh turn — it must not here, since the thread was already paused.
    await drain(
      mockStreamRun(thread_id, "", {
        q1: "bonus_pay",
        q2: "When is my bonus?",
      }),
    );

    expect(mockGetThreadInterrupt(thread_id)).toBeNull();
  });

  it("lists threads most-recently-updated first", () => {
    const { thread_id: first } = mockCreateThread("first thread");
    const { thread_id: second } = mockCreateThread("second thread");
    const listed = mockListThreads(20, 0).map((t) => t.thread_id);
    expect(listed.indexOf(second)).toBeLessThan(listed.indexOf(first));
  });

  it("seeds a small UAT-shaped recent chat history", () => {
    const firstPage = mockListThreads(20, 0);
    const secondPage = mockListThreads(20, 20);

    expect(firstPage).toHaveLength(5);
    expect(secondPage).toHaveLength(0);
    expect(firstPage[0]).toEqual(
      expect.objectContaining({
        thread_id: expect.any(String),
        title: expect.any(String),
        title_status: "ready",
        created_at: expect.any(String),
      }),
    );
  });

  it("loads message history for seeded recent chats", () => {
    const { messages } = mockGetThreadMessageHistory("mock-uat-thread-002");

    expect(messages).toHaveLength(4);
    expect(messages[0]).toMatchObject({ role: "human" });
    expect(messages.at(-1)).toMatchObject({ role: "ai" });
    expect(messages.at(-1)?.hitl?.form?.fields).toHaveLength(4);
    expect(messages.at(-1)?.hitl).toMatchObject({
      type: "ask_user",
      decisions: [],
    });
    expect(
      messages
        .at(-1)
        ?.hitl?.form?.actions?.map((action: any) => action.action),
    ).toEqual(['cancel', 'submit']);
    expect(
      messages
        .at(-1)
        ?.hitl?.form?.fields.map((field: HitlFormField) => field.readonly),
    ).toEqual([true, false, false, false]);
    expect(
      messages.at(-1)?.hitl?.form?.fields.map((field) => field.value),
    ).toEqual([
      "Mock User",
      "hardware",
      "Bengaluru office",
      "Broken laptop screen - requesting a replacement.",
    ]);
  });

  it("deletes a thread", () => {
    const { thread_id } = mockCreateThread("to delete");
    expect(mockDeleteThread(thread_id)).toEqual({ ok: true });
    expect(() => mockGetThreadMetadata(thread_id)).toThrow();
  });

  it("mocks a streamed upstream SSE error using the real BFF stream shape", async () => {
    const { thread_id } = mockCreateThread("hello");
    const res = mockOpenRunStream(thread_id, "mock sse error");

    expect(res.status).toBe(200);
    expect(res.headers.get("content-type")).toContain("text/event-stream");
    await expect(drainResponse(res)).resolves.toContain(
      'event: error\ndata: {"error":"MockSseError","message":"Mock streamed error from agent"}',
    );
  });

  it("mocks a non-OK upstream JSON error using the BFF detail shape", async () => {
    const { thread_id } = mockCreateThread("hello");
    const res = mockOpenRunStream(thread_id, "mock upstream error");

    expect(res.status).toBe(503);
    await expect(res.json()).resolves.toEqual({
      detail: "Mock upstream failure from agent service",
    });
  });

  it("mocks an upstream fetch failure before Next.js receives a response", () => {
    const { thread_id } = mockCreateThread("hello");

    expect(() => mockOpenRunStream(thread_id, "mock upstream throw")).toThrow(
      "mock upstream fetch failed",
    );
  });

  it("mocks a history API failure while keeping thread metadata available", () => {
    expect(mockGetThreadMetadata("mock-history-error")).toEqual({
      title: "Mock history error",
    });
    expect(() => mockGetThreadMessageHistory("mock-history-error")).toThrow(
      "mock history load failed",
    );
  });

  it("canceling one stream does not cancel other concurrent streams", async () => {
    const { thread_id: firstThreadId } = mockCreateThread("hello");
    const { thread_id: secondThreadId } = mockCreateThread("hello");

    const firstReader = mockStreamRun(firstThreadId, "What time is it?").getReader();
    const secondReader = mockStreamRun(secondThreadId, "What time is it?").getReader();

    const decoder = new TextDecoder();
    const firstSecondRead = await secondReader.read();
    expect(firstSecondRead.done).toBe(false);

    // Canceling stream A must not stop stream B's timers or completion.
    await firstReader.cancel();

    let secondSse = decoder.decode(firstSecondRead.value ?? new Uint8Array());
    const secondDrain = (async () => {
      while (true) {
        const { value, done } = await secondReader.read();
        if (done) break;
        secondSse += decoder.decode(value);
      }
      return secondSse;
    })();

    const completedSse = await Promise.race([
      secondDrain,
      new Promise<string>((_, reject) =>
        setTimeout(
          () => reject(new Error("second stream did not complete")),
          200,
        ),
      ),
    ]);

    expect(extractThinkingLabels(completedSse)).toEqual([
      "Reading your message",
      "Checking available mock scenarios",
      "Drafting a response",
    ]);
  });
});
