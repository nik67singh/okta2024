/**
 * In-memory fake of the FastAPI langgraph surface, for `npm run dev:mock`.
 *
 * State lives on `globalThis`, not module scope. Next.js (Turbopack, dev
 * mode) compiles Server Actions and Route Handlers into separate module
 * graphs — `apiClient.ts` (Server Actions) and `langgraphClient.ts` (Route
 * Handlers) each get their *own* instantiation of this module, so a plain
 * module-level `Map` is NOT actually shared between them (confirmed: a
 * thread created via a Server Action came back "not found" from a Route
 * Handler). `globalThis` is the one thing guaranteed to be the same object
 * across every module graph in the same Node process — the same trick
 * `globalThis.prisma` singletons use to survive Next.js dev-mode
 * hot-reload/duplication.
 *
 * Conversation shape: each fresh (non-resume) message is matched against a
 * fixed set of trigger keywords from scenarios.ts — a match pauses
 * with that scenario's canned HITL form; no match gets a canned "thanks for
 * connecting" reply listing example questions to try. A resume (form_values or
 * a plain decision string) always completes with a normal answer — it never
 * immediately re-pauses, to keep manual testing deterministic.
 */

import { formValuesToText } from '../../lib/hitlForm';
import { SCENARIOS, type MockInterrupt, type MockScenario } from './scenarios';
import { RECENT_THREAD_FIXTURES } from './fixtures';
import { TitleStatus, Message, HitlForm } from '../types';

export type { MockInterrupt } from './scenarios';

interface MockThread {
  thread_id: string;
  title: string;
  title_status: TitleStatus;
  created_at: string;
  updated_at: string;
  // Monotonic counter, bumped alongside every `updated_at` write. Two threads
  // created back-to-back within the same test (or the same event loop tick)
  // can get an identical `Date.toISOString()` value — sorting by this instead
  // of the timestamp string keeps "most recently updated first" correct even
  // when wall-clock resolution can't tell two updates apart.
  updatedSeq: number;
  messages: Message[];
  pendingInterrupt: MockInterrupt | null;
}

interface MockChatGlobalState {
  threads: Map<string, MockThread>;
  nextId: number;
  nextUpdatedSeq: number;
}

const GLOBAL_KEY = "__oktaOneMockChatServerState__";

function getState(): MockChatGlobalState {
  const g = globalThis as typeof globalThis & {
    [GLOBAL_KEY]?: MockChatGlobalState;
  };
  if (!g[GLOBAL_KEY]) {
    g[GLOBAL_KEY] = {
      threads: new Map(),
      nextId: 1,
      nextUpdatedSeq: 1,
    };
  }
  return g[GLOBAL_KEY];
}

// Read once per module instantiation — safe, because getState() always
// returns the same globalThis-backed object no matter how many separate
// module graphs re-evaluate this file.
const STATE = getState();
seedRecentThreads(STATE);

// Keep tests fast while making local mock chat feel closer to the real stream.
const IS_TEST_ENV = process.env.NODE_ENV === "test";
const IS_FAST_MOCK = IS_TEST_ENV || process.env.MOCK_AGENT_FAST === "1";
const THINKING_FRAME_DELAY_MS = IS_FAST_MOCK ? 1 : 700;
const STREAM_CLOSE_DELAY_MS = IS_FAST_MOCK ? 1 : 900;
const MAX_RECENT_THREADS = 5;

function nowIso(): string {
  return new Date().toISOString();
}

function newId(prefix: string): string {
  return `${prefix}-${STATE.nextId++}`;
}

function seedRecentThreads(state: MockChatGlobalState): void {
  RECENT_THREAD_FIXTURES.forEach((fixture, index) => {
    const seededThread: MockThread = {
      thread_id: fixture.id,
      title: fixture.title,
      title_status: fixture.title_status,
      created_at: fixture.created_at,
      updated_at: fixture.created_at,
      updatedSeq: RECENT_THREAD_FIXTURES.length - index,
      messages: fixture.messages.map((message) => ({ ...message })),
      pendingInterrupt: null,
    };

    state.threads.set(fixture.id, seededThread);
  });
  state.nextUpdatedSeq = Math.max(
    state.nextUpdatedSeq,
    RECENT_THREAD_FIXTURES.length + 1,
  );
}

function touch(thread: MockThread): void {
  thread.updated_at = nowIso();
  thread.updatedSeq = STATE.nextUpdatedSeq++;
}

function requireThread(threadId: string): MockThread {
  const thread = STATE.threads.get(threadId);
  if (!thread) {
    throw new Error(`mock thread not found: ${threadId}`);
  }
  return thread;
}

function fallbackTitle(prompt: string): string {
  const words = prompt.trim().split(/\s+/).slice(0, 6).join(" ");
  return words ? words[0].toUpperCase() + words.slice(1) : "New conversation";
}

function findScenario(message: string): MockScenario | undefined {
  const lower = message.toLowerCase();
  return SCENARIOS.find((scenario) =>
    scenario.triggers.some((trigger) => lower.includes(trigger)),
  );
}

function cloneInterrupt(interrupt: MockInterrupt): MockInterrupt {
  // Deep-ish clone so callers mutating a returned interrupt never corrupt the
  // canned scenario for the next thread that hits it.
  return JSON.parse(JSON.stringify(interrupt)) as MockInterrupt;
}

function fallbackAnswer(): string {
  // `- ` markdown list syntax, not a bare "•" — the response renders through
  // react-markdown, where a single "\n" alone doesn't start a new paragraph
  // (needs "\n\n"), but consecutive "- " lines are recognized as one list.
  const examples = SCENARIOS.map((scenario) => `- ${scenario.example}`).join(
    "\n",
  );
  return `Thanks for connecting! Here are some things you can ask me:\n\n${examples}`;
}

function formValuesToDisplayText(
  form: HitlForm | null | undefined,
  message: string,
  formValues: Record<string, string>,
): string {
  if (!form) return message.trim() || Object.values(formValues).join(", ");
  return formValuesToText(form, formValues);
}

function isMockHistoryErrorThread(threadId: string): boolean {
  return threadId === "mock-history-error";
}

function mockSseErrorStream(
  error: string,
  message: string,
): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(
        encoder.encode(
          `event: error\ndata: ${JSON.stringify({ error, message })}\n\n`,
        ),
      );
      controller.close();
    },
  });
}

// ── Public mock API — mirrors apiClient.ts / langgraphClient.ts signatures ──

export function mockCreateThread(
  prompt?: string,
  title?: string,
): { thread_id: string } {
  const threadId = newId("mock-thread");
  const now = nowIso();
  STATE.threads.set(threadId, {
    thread_id: threadId,
    title: title || (prompt ? fallbackTitle(prompt) : "New conversation"),
    title_status: "ready",
    created_at: now,
    updated_at: now,
    updatedSeq: STATE.nextUpdatedSeq++,
    messages: [],
    pendingInterrupt: null,
  });
  return { thread_id: threadId };
}

export function mockListThreads(limit: number, offset: number) {
  const all = [...STATE.threads.values()].sort(
    (a, b) => b.updatedSeq - a.updatedSeq,
  );
  return all
    .slice(offset, Math.min(offset + limit, MAX_RECENT_THREADS))
    .map((t) => ({
      thread_id: t.thread_id,
      title: t.title,
      title_status: t.title_status,
      created_at: t.created_at,
      updated_at: t.updated_at,
    }));
}

export function mockGetThreadMetadata(threadId: string): { title: string } {
  if (isMockHistoryErrorThread(threadId)) {
    return { title: "Mock history error" };
  }
  return { title: requireThread(threadId).title };
}

export function mockGetThreadMessageHistory(threadId: string): {
  messages: Message[];
} {
  if (isMockHistoryErrorThread(threadId)) {
    throw new Error("mock history load failed");
  }
  return { messages: requireThread(threadId).messages };
}

export function mockGetThreadInterrupt(threadId: string): MockInterrupt | null {
  return requireThread(threadId).pendingInterrupt;
}

export function mockDeleteThread(threadId: string): { ok: boolean } {
  STATE.threads.delete(threadId);
  return { ok: true };
}

export function mockSubmitFeedback(): { ok: boolean } {
  // Feedback isn't persisted in mock mode — there's no store to check it
  // against, and nothing downstream reads it back.
  return { ok: true };
}

export function mockOpenRunStream(
  threadId: string,
  message: string,
  formValues?: Record<string, string>,
): Response {
  const lower = message.toLowerCase();
  if (lower.includes("mock sse error")) {
    return new Response(
      mockSseErrorStream("MockSseError", "Mock streamed error from agent"),
      {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      },
    );
  }

  if (lower.includes("mock upstream error")) {
    return Response.json(
      { detail: "Mock upstream failure from agent service" },
      { status: 503 },
    );
  }

  if (lower.includes("mock upstream throw")) {
    throw new Error("mock upstream fetch failed");
  }

  return new Response(mockStreamRun(threadId, message, formValues), {
    status: 200,
    headers: { "Content-Type": "text/event-stream" },
  });
}

/** Advances the mock conversation and returns the SSE bytes `runAgent()`
 * expects — the same shape a real LangGraph stream would send. */
export function mockStreamRun(
  threadId: string,
  message: string,
  formValues?: Record<string, string>,
): ReadableStream<Uint8Array> {
  const thread = requireThread(threadId);
  const encoder = new TextEncoder();
  const wasPaused = thread.pendingInterrupt;

  let thinkingLabels: string[];
  let answer: string;

  if (wasPaused) {
    const displayText = formValues
      ? formValuesToDisplayText(wasPaused.form, message, formValues)
      : message;
    thread.messages.push({
      id: newId("mock-msg"),
      role: "human",
      content: displayText,
      timestamp: nowIso(),
    });
    if (formValues) {
      // Keep metadata/title polling deterministic: after form submit, return
      // the exact submitted summary from thread metadata.
      thread.title = displayText;
      thread.title_status = "ready";
    }
    thread.pendingInterrupt = null;

    if (
      wasPaused.type === "tool_approval" &&
      message.trim().toLowerCase() === "approve"
    ) {
      thinkingLabels = [
        "Reading your approval",
        "Submitting the request",
        "Finalizing confirmation",
      ];
      answer =
        "Done — I've submitted the request. You'll hear back once it's processed.";
    } else if (wasPaused.type === "tool_approval") {
      thinkingLabels = [
        "Reading your decision",
        "Noting your feedback",
        "Stopping the request",
      ];
      answer =
        "Got it, I won't proceed. Let me know if you'd like to try again.";
    } else {
      thinkingLabels = [
        "Reading the submitted details",
        "Checking the form values",
        "Preparing the follow-up",
      ];
      answer = `Thanks — using "${displayText}", I'll follow up once that's been handled.`;
    }
  } else {
    thread.messages.push({
      id: newId("mock-msg"),
      role: "human",
      content: message,
      timestamp: nowIso(),
    });

    const matched = findScenario(message);
    if (matched) {
      thread.pendingInterrupt = cloneInterrupt(matched.interrupt);
      thinkingLabels =
        matched.interrupt.type === "tool_approval"
          ? [
              "Reviewing your request",
              "Preparing action details",
              "Waiting for your approval",
            ]
          : [
              "Reviewing your request",
              "Checking what details are missing",
              "Preparing the form",
            ];
      answer = "";
    } else {
      thinkingLabels = [
        "Reading your message",
        "Checking available mock scenarios",
        "Drafting a response",
      ];
      answer = fallbackAnswer();
    }
  }

  if (answer) {
    thread.messages.push({
      id: newId("mock-msg"),
      role: "ai",
      content: answer,
      timestamp: nowIso(),
      thinking_steps: thinkingLabels.map((text) => ({ node: "mock", text })),
    });
  }
  touch(thread);

  let closed = false;
  const streamTimers = new Set<ReturnType<typeof setTimeout>>();

  return new ReadableStream<Uint8Array>({
    start(controller) {
      const schedule = (callback: () => void, delay: number) => {
        const timer = setTimeout(() => {
          streamTimers.delete(timer);
          if (!closed) callback();
        }, delay);
        streamTimers.add(timer);
      };

      const thinkingFrame = (label: string) =>
        `event: values\ndata: ${JSON.stringify({
          ui: [
            {
              name: "thinking",
              props: { steps: [{ node: "mock", text: label }] },
            },
          ],
        })}\n\n`;

      let index = 0;
      const sendNext = () => {
        if (closed) return;
        const label = thinkingLabels[index++];
        if (label) {
          try {
            controller.enqueue(encoder.encode(thinkingFrame(label)));
          } catch {
            closed = true;
            return;
          }
          schedule(sendNext, THINKING_FRAME_DELAY_MS);
          return;
        }
        schedule(() => {
          closed = true;
          controller.close();
        }, STREAM_CLOSE_DELAY_MS);
      };

      sendNext();
    },
    cancel() {
      closed = true;
      for (const timer of streamTimers) clearTimeout(timer);
      streamTimers.clear();
    },
  });
}
