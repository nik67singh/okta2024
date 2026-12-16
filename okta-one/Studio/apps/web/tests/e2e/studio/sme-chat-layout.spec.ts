import { expect, test } from "@playwright/test";
import axe from "axe-core";
import { encode } from "next-auth/jwt";

const reviewer = {
  id: "reviewer-1",
  name: "Sam Reviewer",
  email: "sam.reviewer@okta.com",
};

const skills = [
  {
    skill_id: "skill-benefits",
    skill_name: "Benefits advisor",
    skill_description: "Answers employee benefit questions.",
    status: "approved",
    created_at: "2026-10-01T08:00:00Z",
    updated_at: "2026-10-08T08:00:00Z",
    tools: [],
  },
  ...[
    ["skill-compliance", "Compliance & ethics"],
    ["skill-escalation", "Escalation"],
    ["skill-contracts", "Contract negotiation"],
    ["skill-workday", "Workday self-service"],
    ["skill-nexus", "Nexus knowledge"],
    ["skill-kota", "Kota"],
  ].map(([skill_id, skill_name]) => ({
    skill_id,
    skill_name,
    skill_description: `${skill_name} mock skill.`,
    status: "active",
    created_at: "2026-10-01T08:00:00Z",
    updated_at: "2026-10-08T08:00:00Z",
    tools: [],
  })),
];

const threads = [
  {
    thread_id: "thread-mileage",
    created_at: "2026-10-08T08:00:00Z",
    updated_at: "2026-10-08T09:00:00Z",
    title: "UK mileage reimbursement",
    title_status: "ready",
    metadata: {
      user_sub: reviewer.id,
      channel: "web",
      pinned_skill_ids: ["skill-benefits"],
    },
  },
  {
    thread_id: "thread-benefits",
    created_at: "2026-10-07T08:00:00Z",
    updated_at: "2026-10-07T09:00:00Z",
    title: "Benefits enrollment",
    title_status: "ready",
    metadata: {
      user_sub: reviewer.id,
      channel: "web",
      pinned_skill_ids: ["skill-benefits"],
    },
  },
];

let pendingInterrupt: unknown = null;

test.beforeEach(async ({ context, baseURL }) => {
  pendingInterrupt = null;
  test.skip(!baseURL, "Requires a configured base URL");
  const secret = process.env.AUTH_SECRET ?? process.env.NEXTAUTH_SECRET;
  test.skip(!secret, "Requires the local auth secret");

  const cookieName = "authjs.session-token";
  await context.addCookies([
    {
      name: cookieName,
      value: await encode({
        secret: secret!,
        salt: cookieName,
        token: {
          sub: reviewer.id,
          email: reviewer.email,
          name: reviewer.name,
          accessTokenExpires: Date.now() + 3_600_000,
        },
      }),
      url: baseURL!,
      httpOnly: true,
      sameSite: "Lax",
    },
  ]);

  await context.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const bodies: Record<string, unknown> = {
      "/api/auth/session": {
        user: reviewer,
        expires: "2099-01-01T00:00:00Z",
      },
      "/api/rbac/access": {
        isSuperAdmin: false,
        isReviewer: true,
        email: reviewer.email,
        effectiveRole: "skill_sme",
        ownership: { skill: [] },
        policies: {
          "chat:use": {
            allowed: true,
            filterByOwner: false,
            skillNames: ["Benefits advisor"],
          },
        },
      },
      "/api/studio/skills": skills,
      "/api/okta-one/auth/me": { user: reviewer },
      "/api/okta-one/langgraph/threads": { threads },
      "/api/okta-one/langgraph/threads/thread-mileage/history": {
        messages: [
          {
            id: "question-1",
            role: "human",
            content: "What's the UK mileage reimbursement rate?",
            timestamp: "2026-10-08T08:30:00Z",
          },
          {
            id: "answer-1",
            role: "ai",
            content:
              "The UK mileage rate is 45 pence per mile.\n\nThis covers: • Personal car mileage • Approved business travel • Required receipts",
            timestamp: "2026-10-08T08:30:02Z",
            routed_skill: "Benefits advisor",
            routed_skills: [
              "Benefits advisor",
              "Travel policy",
              "Expense support",
              "UK payroll",
            ],
            thinking_steps: [
              {
                node: "policy_lookup",
                text: "The user is asking about the UK mileage reimbursement rate for personal car usage. I checked the current Okta T&E policy for the UK region and confirmed the applicable rate and mileage threshold.",
              },
            ],
            source_list: [
              { uri: "https://example.test/policy", title: "UK T&E Policy" },
            ],
          },
        ],
      },
      "/api/okta-one/langgraph/threads/thread-benefits/history": {
        messages: [
          {
            id: "question-benefits",
            role: "human",
            content: "When can I update my benefits?",
            timestamp: "2026-10-07T08:30:00Z",
          },
          {
            id: "answer-benefits",
            role: "ai",
            content: "You can update your benefits during open enrollment.",
            timestamp: "2026-10-07T08:30:02Z",
            routed_skill: "Benefits advisor",
            routed_skills: ["Benefits advisor"],
          },
        ],
      },
    };

    if (path.includes("/interrupt")) {
      if (pendingInterrupt) {
        await route.fulfill({ json: pendingInterrupt });
        return;
      }
      await route.fulfill({ status: 404, json: { detail: "not_found" } });
      return;
    }
    if (path in bodies) {
      await route.fulfill({ json: bodies[path] });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "not_found" } });
  });
});

test("shows responsive SME shell and conversation shimmers", async ({
  page,
}) => {
  let releaseSkills: () => void = () => {};
  const skillsGate = new Promise<void>((resolve) => {
    releaseSkills = resolve;
  });
  await page.route("**/api/studio/skills", async (route) => {
    await skillsGate;
    await route.fulfill({ json: skills });
  });

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const shellSkeleton = page.getByRole("status", {
    name: "Loading chat",
  });
  await expect(shellSkeleton).toBeVisible();
  const loadingShell = page.locator("#studio-reviewer-chat");
  expect(
    await loadingShell.locator(".MuiSkeleton-root").count(),
  ).toBeGreaterThan(8);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);

  await page.addScriptTag({ content: axe.source });
  expect(
    await loadingShell.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map(
        (violation) => violation.id,
      );
    }),
  ).toEqual([]);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-shell-loading.png" });
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(shellSkeleton).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-shell-loading-mobile.png" });
  }
  releaseSkills();
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(page.getByRole("button", { name: "New chat" })).toBeVisible();
  await page.unroute("**/api/studio/skills");

  let releaseHistory: () => void = () => {};
  const historyGate = new Promise<void>((resolve) => {
    releaseHistory = resolve;
  });
  await page.route(
    "**/api/okta-one/langgraph/threads/thread-mileage/history",
    async (route) => {
      await historyGate;
      await route.fulfill({
        json: {
          messages: [
            {
              id: "question-loading",
              role: "human",
              content: "Loaded question",
              timestamp: "2026-10-08T08:30:00Z",
            },
          ],
        },
      });
    },
  );
  await page.getByRole("button", { name: "UK mileage reimbursement" }).click();
  await expect(page).toHaveURL(/\/thread\/thread-mileage$/);
  const conversationSkeleton = page.getByRole("status", {
    name: "Loading chat",
  });
  await expect(conversationSkeleton).toBeVisible();
  await expect(conversationSkeleton.locator(".MuiSkeleton-root")).toHaveCount(
    16,
  );
  await expect(page.getByTestId("question-loading")).toHaveCount(2);
  const headerLoading = page.getByTestId("chat-header-loading");
  await expect(headerLoading).toBeVisible();
  const [headerBox, contentBox] = await Promise.all([
    headerLoading.boundingBox(),
    page.getByTestId("conversation-content").boundingBox(),
  ]);
  expect(headerBox).not.toBeNull();
  expect(contentBox).not.toBeNull();
  expect(Math.abs(headerBox!.x - contentBox!.x)).toBeLessThanOrEqual(1);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-conversation-loading.png" });
  }
  expect(
    await conversationSkeleton.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map(
        (violation) => violation.id,
      );
    }),
  ).toEqual([]);

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByTestId("question-loading")).toHaveCount(2);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({
      path: "/tmp/sme-chat-conversation-loading-mobile.png",
    });
  }

  releaseHistory();
  await expect(page.getByText("Loaded question")).toBeVisible();
});

test("does not flash the disconnected state while checking an existing Okta One connection", async ({
  page,
}) => {
  let releaseConnectionCheck: () => void = () => {};
  const connectionGate = new Promise<void>((resolve) => {
    releaseConnectionCheck = resolve;
  });
  let connectionChecks = 0;
  await page.route("**/api/okta-one/auth/me", async (route) => {
    connectionChecks += 1;
    if (connectionChecks === 1) {
      await route.fulfill({ status: 428, json: { detail: "not_connected" } });
      return;
    }
    await connectionGate;
    await route.fulfill({ json: { user: reviewer } });
  });

  await page.goto("/thread/thread-mileage");

  await expect(
    page.getByRole("status", { name: "Loading chat" }),
  ).toBeVisible();
  const historyLoading = page.getByRole("status", {
    name: "Loading conversation...",
  });
  await expect(historyLoading).toBeVisible();
  await expect(historyLoading.locator(".MuiSkeleton-root")).toHaveCount(6);
  const sidebarShimmer = historyLoading.locator(".MuiSkeleton-root").first();
  const chatShimmer = page
    .getByRole("status", { name: "Loading chat" })
    .locator(".MuiSkeleton-root")
    .first();
  const shimmerAppearance = async (locator: typeof sidebarShimmer) =>
    locator.evaluate((element) => {
      const style = window.getComputedStyle(element);
      const wave = window.getComputedStyle(element, "::after");
      return {
        backgroundColor: style.backgroundColor,
        borderRadius: style.borderRadius,
        waveBackground: wave.backgroundImage,
      };
    });
  expect(await shimmerAppearance(sidebarShimmer)).toEqual(
    await shimmerAppearance(chatShimmer),
  );
  await page.emulateMedia({ reducedMotion: "reduce" });
  const reducedMotionAppearance = async (locator: typeof sidebarShimmer) =>
    locator.evaluate((element) => {
      const style = window.getComputedStyle(element);
      const wave = window.getComputedStyle(element, "::after");
      return {
        animationName: style.animationName,
        waveAnimationName: wave.animationName,
        waveDisplay: wave.display,
      };
    });
  expect(await reducedMotionAppearance(sidebarShimmer)).toEqual(
    await reducedMotionAppearance(chatShimmer),
  );
  expect(await reducedMotionAppearance(sidebarShimmer)).toEqual({
    animationName: "none",
    waveAnimationName: "none",
    waveDisplay: "none",
  });
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({
      path: "/tmp/sme-chat-history-loading-reduced-motion.png",
    });
  }
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await expect(page.getByText("Loading conversation...")).toHaveCount(0);
  await expect(page.getByText("No conversations yet")).toHaveCount(0);
  await page.addScriptTag({ content: axe.source });
  expect(
    await historyLoading.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map(
        (violation) => violation.id,
      );
    }),
  ).toEqual([]);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-history-loading.png" });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Open chat history" }).click();
  const mobileDrawer = page.locator(".MuiDrawer-paper");
  await expect(mobileDrawer).toHaveCSS("width", "300px");
  await expect
    .poll(async () => (await mobileDrawer.boundingBox())?.x)
    .toBeCloseTo(0, 0);
  const mobileHistoryLoading = page.getByRole("status", {
    name: "Loading conversation...",
  });
  await expect(mobileHistoryLoading.locator(".MuiSkeleton-root")).toHaveCount(
    6,
  );
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-history-loading-mobile.png" });
  }
  await page.getByRole("button", { name: "Close Chat history" }).click();
  await expect(
    page.getByText("Connect Okta One resources to start chatting."),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", {
      name: /Connect Okta One Coworker Skills/i,
    }),
  ).toHaveCount(0);

  releaseConnectionCheck();
  await expect(page.getByRole("status", { name: "Loading chat" })).toHaveCount(
    0,
  );
  await expect(
    page.getByText("The UK mileage rate is 45 pence per mile"),
  ).toBeVisible();
});

test("preserves the loaded thread and exposes reconnect when Okta One disconnects", async ({
  page,
}) => {
  await page.route(
    "**/api/okta-one/v2/langgraph/threads/thread-mileage/runs/stream",
    async (route) => {
      await route.fulfill({
        status: 401,
        json: { detail: "Unauthorized: re-authenticate and retry" },
      });
    },
  );

  await page.goto("/thread/thread-mileage");
  const response = page.getByText("The UK mileage rate is 45 pence per mile");
  await expect(response).toBeVisible();

  const messageInput = page.getByRole("textbox", { name: "Message input" });
  await messageInput.fill("Can you confirm that?");
  await page.getByRole("button", { name: "Send message" }).click();

  await expect(
    page.getByRole("button", {
      name: /Connect Okta One Coworker Skills/i,
    }),
  ).toBeVisible();
  await expect(messageInput).toBeDisabled();
  await expect(response).toBeVisible();
  await expect(
    page.getByText("Not connected to Okta One. Reconnect, then try again."),
  ).toBeVisible();
  await expect(
    page.getByText("Connect Okta One resources to start chatting."),
  ).toHaveCount(0);
  await page.addScriptTag({ content: axe.source });
  expect(
    await page.locator("#studio-reviewer-chat").evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map(
        (violation) => violation.id,
      );
    }),
  ).toEqual([]);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-disconnected.png" });
  }
});

test("renders the SME chat shell and adapts history navigation for mobile", async ({
  page,
}) => {
  let releaseRun: () => void = () => {};
  const runGate = new Promise<void>((resolve) => {
    releaseRun = resolve;
  });
  await page.route(
    "**/api/okta-one/v2/langgraph/threads/thread-mileage/runs/stream",
    async (route) => {
      await runGate;
      await route.fulfill({
        contentType: "text/event-stream",
        body: 'event: custom\ndata: {"name":"thinking","props":{"steps":[{"text":"Checking policy"}]}}\n\n',
      });
    },
  );
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");

  const chat = page.getByRole("region", { name: "Coworker skill chat" });
  await expect(chat).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "Chat history" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "New chat" })).toBeVisible();
  await expect(
    page.getByRole("form", { name: "Send a chat message" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "UK mileage reimbursement" }).click();
  await expect(
    chat.getByRole("heading", { name: "UK mileage reimbursement" }),
  ).toBeVisible();
  await expect(chat.getByText("Routed coworker skill")).toBeVisible();
  const thinkingToggle = chat.getByRole("button", { name: "Thinking" });
  await expect(thinkingToggle).toBeVisible();
  const responseText = chat.getByText(
    "The UK mileage rate is 45 pence per mile",
  );
  await expect(responseText).toBeVisible();
  await expect(chat.getByRole("listitem")).toHaveCount(3);
  expect((await thinkingToggle.boundingBox())?.y).toBeLessThan(
    (await responseText.boundingBox())?.y ?? Number.POSITIVE_INFINITY,
  );
  await thinkingToggle.click();
  await expect(
    chat.getByText(/The user is asking about the UK mileage/),
  ).toBeVisible();
  await expect(chat.locator(".thinking-step__marker")).toBeVisible();
  expect(
    await responseText.evaluate((element) => {
      const style = window.getComputedStyle(element);
      return {
        color: style.color,
        fontFamily: style.fontFamily,
        fontSize: style.fontSize,
        fontWeight: style.fontWeight,
        lineHeight: style.lineHeight,
      };
    }),
  ).toMatchObject({
    color: "rgb(39, 39, 39)",
    fontFamily: expect.stringContaining("Inter"),
    fontSize: "14px",
    fontWeight: "400",
    lineHeight: "22.4px",
  });
  const sourceTrigger = chat.getByText("Referenced from 1 source");
  await expect(sourceTrigger).toBeVisible();
  await sourceTrigger.getByRole("button", { name: "1 source" }).hover();
  await expect(page.getByRole("link", { name: "UK T&E Policy" })).toBeVisible();
  const feedbackActions = chat.getByRole("group", {
    name: "Response feedback",
  });
  await expect(
    feedbackActions.getByRole("button", { name: "Wrong agent" }),
  ).toHaveCount(0);
  const feedbackButtons = [
    feedbackActions.getByRole("button", { name: "Thumbs up" }),
    feedbackActions.getByRole("button", { name: "Thumbs down" }),
    feedbackActions.getByRole("button", { name: "Copy response" }),
  ];
  const feedbackButtonBoxes = await Promise.all(
    feedbackButtons.map((button) => button.boundingBox()),
  );
  for (const box of feedbackButtonBoxes) {
    expect(box?.width).toBe(28);
    expect(box?.height).toBe(28);
  }
  expect(feedbackButtonBoxes[1]!.x - feedbackButtonBoxes[0]!.x).toBe(36);
  expect(feedbackButtonBoxes[2]!.x - feedbackButtonBoxes[1]!.x).toBe(36);
  await expect(feedbackActions.locator(".MuiSvgIcon-root")).toHaveCount(3);

  const sidebarBox = await page
    .getByRole("complementary", { name: "Chat history" })
    .boundingBox();
  const composerBox = await page
    .getByRole("form", { name: "Send a chat message" })
    .boundingBox();
  const messageInputBox = await page
    .getByRole("textbox", { name: "Message input" })
    .boundingBox();
  const sendButtonBox = await page
    .getByRole("button", { name: "Send message" })
    .boundingBox();
  expect(sidebarBox?.width).toBe(300);
  expect(composerBox?.y).toBeGreaterThan(700);
  expect(messageInputBox?.height).toBe(40);
  expect(sendButtonBox?.height).toBe(40);
  expect(sendButtonBox?.width).toBe(90);
  const messageInput = page.getByRole("textbox", { name: "Message input" });
  await messageInput.focus();
  await expect
    .poll(() =>
      messageInput.evaluate((element) => {
        const style = window.getComputedStyle(element);
        return style.boxShadow;
      }),
    )
    .toBe("rgba(117, 73, 243, 0.4) 0px 0px 12px 0px");
  expect(
    await messageInput.evaluate((element) => {
      const style = window.getComputedStyle(element);
      return {
        borderColor: style.borderColor,
        borderWidth: style.borderWidth,
      };
    }),
  ).toMatchObject({
    borderColor: "rgb(141, 141, 141)",
    borderWidth: "1px",
  });
  await expect(
    page.getByRole("button", { name: "Send message" }),
  ).toBeVisible();

  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-desktop.png" });
  }

  await page.setViewportSize({ width: 1920, height: 1080 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await expect(
    page.getByRole("form", { name: "Send a chat message" }),
  ).toBeVisible();
  const largeHeaderBox = await chat
    .getByRole("heading", { name: "UK mileage reimbursement" })
    .boundingBox();
  const largeResponseBox = await responseText.boundingBox();
  const largeQuestionBox = await chat
    .getByText("What's the UK mileage reimbursement rate?")
    .boundingBox();
  const largeInputBox = await page
    .getByRole("textbox", { name: "Message input" })
    .boundingBox();
  expect(largeHeaderBox!.x).toBeCloseTo(largeResponseBox!.x, 0);
  expect(largeHeaderBox!.x).toBeCloseTo(largeInputBox!.x, 0);
  expect(largeQuestionBox!.y - largeHeaderBox!.y).toBeGreaterThanOrEqual(70);
  expect(largeQuestionBox!.y - largeHeaderBox!.y).toBeLessThanOrEqual(130);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-large.png" });
  }

  for (const viewportWidth of [1920, 2560, 3840]) {
    await page.setViewportSize({ width: viewportWidth, height: 1080 });
    const [headerRail, conversationRail, composerRail] = await Promise.all([
      page.getByTestId("chat-header-content").boundingBox(),
      page.getByTestId("conversation-content").boundingBox(),
      page.getByTestId("composer-content").boundingBox(),
    ]);
    for (const rail of [headerRail, conversationRail, composerRail]) {
      expect(rail).not.toBeNull();
      expect(rail!.width).toBeCloseTo(1038, 0);
    }
    expect(headerRail!.x).toBeCloseTo(conversationRail!.x, 0);
    expect(headerRail!.x).toBeCloseTo(composerRail!.x, 0);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
  }
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-ultrawide-3840.png" });
  }

  // Tailwind switches the shell to two columns at 768px. Keep the history
  // navigation on that same breakpoint so the 768-899px range cannot reserve
  // an invisible sidebar column and squeeze the conversation.
  await page.setViewportSize({ width: 800, height: 844 });
  await expect(
    page.getByRole("complementary", { name: "Chat history" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Open chat history" }),
  ).toBeHidden();
  expect(
    (await page.getByTestId("chat-scroll-region").boundingBox())?.width,
  ).toBeGreaterThan(480);

  await page.setViewportSize({ width: 767, height: 844 });
  await expect(
    page.getByRole("complementary", { name: "Chat history" }),
  ).toBeHidden();
  const openHistoryButton = page.getByRole("button", {
    name: "Open chat history",
  });
  const menuBox = await openHistoryButton.boundingBox();
  const mobileTitleBox = await chat
    .getByRole("heading", { name: "UK mileage reimbursement" })
    .boundingBox();
  const threadMetadataBox = await chat.getByText(/Thread ID:/).boundingBox();
  const threadMetadata = chat.getByText("Thread ID: thread-mileage");
  await expect(threadMetadata).toBeVisible();
  expect(
    await threadMetadata.evaluate((element) => ({
      overflow: window.getComputedStyle(element).overflow,
      textOverflow: window.getComputedStyle(element).textOverflow,
      whiteSpace: window.getComputedStyle(element).whiteSpace,
    })),
  ).toMatchObject({
    overflow: "visible",
    textOverflow: "clip",
    whiteSpace: "normal",
  });
  expect(menuBox).toMatchObject({ width: 44, height: 44 });
  expect(await openHistoryButton.locator("svg").boundingBox()).toMatchObject({
    width: 24,
    height: 24,
  });
  expect(Math.abs(menuBox!.y - mobileTitleBox!.y)).toBeLessThanOrEqual(4);
  expect(threadMetadataBox!.x).toBeCloseTo(mobileTitleBox!.x, 0);
  expect(
    (await page.getByTestId("chat-scroll-region").boundingBox())?.width,
  ).toBeGreaterThan(700);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-767.png" });
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(
    page.getByRole("complementary", { name: "Chat history" }),
  ).toBeHidden();
  await page.getByRole("button", { name: "Open chat history" }).click();
  await expect(
    page.getByRole("heading", { name: "Chat history", level: 2 }).first(),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Close Chat history" }),
  ).toBeVisible();
  const mobileDrawer = page.locator(".MuiDrawer-paper");
  await expect.poll(async () => (await mobileDrawer.boundingBox())?.x).toBe(0);
  expect((await mobileDrawer.boundingBox())?.width).toBeLessThanOrEqual(300);
  expect((await mobileDrawer.boundingBox())?.width).toBeGreaterThan(250);

  await page.getByRole("button", { name: "Close Chat history" }).click();
  await expect(mobileDrawer).toBeHidden();
  await expect(
    page.getByRole("form", { name: "Send a chat message" }),
  ).toBeVisible();
  await page
    .getByRole("textbox", { name: "Message input" })
    .fill("Can you clarify this answer?");
  await expect(
    page.getByRole("button", { name: "Send message" }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByText("Thinking...")).toBeVisible();
  await expect(page.getByRole("img", { name: "Dex" })).toBeVisible();
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-thinking-loading.png" });
  }
  releaseRun();
  await expect(page.getByText("Thinking...")).toBeHidden();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);

  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-mobile.png" });
  }

  await page.setViewportSize({ width: 320, height: 700 });
  await page.getByRole("button", { name: "Open chat history" }).click();
  await expect
    .poll(async () => (await mobileDrawer.boundingBox())?.width)
    .toBeLessThan(300);
  await page.getByRole("button", { name: "Close Chat history" }).click();
  await expect(
    page.getByRole("form", { name: "Send a chat message" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});

test("shows single-skill and multi-skill routing in the chat", async ({
  page,
}) => {
  await page.goto("/");

  await page.getByRole("button", { name: "Benefits enrollment" }).click();
  const chat = page.getByRole("region", { name: "Coworker skill chat" });
  await expect(
    chat.getByText("Routed coworker skill", { exact: true }),
  ).toBeVisible();
  await expect(
    chat.getByLabel("Benefits advisor", { exact: true }),
  ).toContainText("Benefits advisor");
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-single-skill-routing.png" });
  }

  await page.getByRole("button", { name: "UK mileage reimbursement" }).click();
  await expect(
    chat.getByText("Routed coworker skill", { exact: true }),
  ).toBeVisible();
  const routedSkills = chat.getByLabel(
    "Benefits advisor, Travel policy, Expense support, UK payroll",
    { exact: true },
  );
  await expect(routedSkills).toContainText("Benefits advisor +3");
  await routedSkills.hover();
  const tooltip = page.getByRole("tooltip");
  await expect(tooltip).toBeVisible();
  await expect(tooltip).toContainText("Benefits advisor");
  await expect(tooltip).toContainText("Travel policy");
  await expect(tooltip).toContainText("Expense support");
  await expect(tooltip).toContainText("UK payroll");
  await expect(tooltip).toHaveCSS("font-size", "14px");
  await page.addScriptTag({ content: axe.source });
  expect(
    await tooltip.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map(
        (violation) => violation.id,
      );
    }),
  ).toEqual([]);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-multi-skill-routing.png" });
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await routedSkills.focus();
  await expect(tooltip).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({
      path: "/tmp/sme-chat-multi-skill-routing-mobile.png",
    });
  }
});

test("matches Dex HITL action hierarchy", async ({ page }) => {
  pendingInterrupt = {
    type: "tool_approval",
    prompt: "Review the incident before submitting.",
    form: {
      title: "Create Hardware Incident",
      caption:
        "Review the details, then Submit to create the ticket or Cancel.",
      fields: [
        {
          id: "summary",
          component_type: "markdown",
          label: "Create Hardware Incident",
          value:
            "Issue: Work PC/laptop will not power on\n\nLocation: Bengaluru office, India (IN)",
          readonly: true,
        },
      ],
      actions: [
        { id: "submit", label: "Submit", action: "submit" },
        { id: "cancel", label: "Cancel", action: "cancel" },
      ],
    },
  };

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.getByRole("button", { name: "UK mileage reimbursement" }).click();

  const hitlHeading = page.getByRole("heading", {
    name: "Create Hardware Incident",
  });
  await expect(hitlHeading).toBeVisible();
  const hitlCard = hitlHeading.locator("xpath=ancestor::form/../..");
  const hitlCardBox = await hitlCard.boundingBox();
  expect(hitlCardBox).not.toBeNull();
  expect(hitlCardBox!.width).toBeLessThanOrEqual(896);
  const chatRegion = page.getByRole("region", { name: "Coworker skill chat" });
  const cancel = chatRegion.getByRole("button", { name: "Cancel" });
  const submit = chatRegion.getByRole("button", { name: "Submit" });
  await expect(cancel).toBeVisible();
  await expect(submit).toBeVisible();

  const cancelStyles = await cancel.evaluate((element) => {
    const style = window.getComputedStyle(element);
    return {
      backgroundColor: style.backgroundColor,
      borderWidth: style.borderWidth,
    };
  });
  const submitStyles = await submit.evaluate((element) => {
    const style = window.getComputedStyle(element);
    return {
      backgroundColor: style.backgroundColor,
      color: style.color,
    };
  });
  expect(cancelStyles).toMatchObject({
    backgroundColor: "rgba(0, 0, 0, 0)",
    borderWidth: "0px",
  });
  expect(submitStyles.backgroundColor).not.toBe("rgba(0, 0, 0, 0)");
  expect(submitStyles.color).toBe("rgb(255, 255, 255)");
  expect((await cancel.boundingBox())!.x).toBeLessThan(
    (await submit.boundingBox())!.x,
  );

  await page.setViewportSize({ width: 390, height: 844 });
  const mobileHitlCardBox = await hitlCard.boundingBox();
  expect(mobileHitlCardBox).not.toBeNull();
  expect(mobileHitlCardBox!.x).toBeGreaterThan(0);
  expect(mobileHitlCardBox!.x).toBeCloseTo(
    390 - mobileHitlCardBox!.x - mobileHitlCardBox!.width,
    0,
  );
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);

  await page.addScriptTag({ content: axe.source });
  expect(
    await chatRegion.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map(
        (violation) => violation.id,
      );
    }),
  ).toEqual([]);

  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-hitl.png" });
  }
});

test("supports accessible keyboard navigation across chat and history", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");

  const historyNavigation = page.getByRole("navigation", {
    name: "Chat history",
  });
  const mileageThread = historyNavigation.getByRole("button", {
    name: /UK mileage reimbursement/,
  });
  await mileageThread.focus();
  await expect(mileageThread).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/thread\/thread-mileage$/);
  await expect(mileageThread).toHaveAttribute("aria-current", "page");

  const chatRegion = page.getByRole("region", {
    name: "Coworker skill chat",
  });
  await expect(
    chatRegion.getByRole("heading", { name: "UK mileage reimbursement" }),
  ).toBeVisible();
  await expect(
    chatRegion.getByRole("button", { name: "Copy thread ID" }),
  ).toBeVisible();
  await expect(
    chatRegion.getByRole("button", { name: "Thinking" }),
  ).toHaveAttribute("aria-expanded");

  const feedbackGroup = chatRegion.getByRole("group", {
    name: "Response feedback",
  });
  await expect(
    feedbackGroup.getByRole("button", { name: "Thumbs up" }),
  ).toBeVisible();
  await expect(
    feedbackGroup.getByRole("button", { name: "Thumbs down" }),
  ).toBeVisible();
  await expect(
    feedbackGroup.getByRole("button", { name: "Copy response" }),
  ).toBeVisible();

  const composer = page.getByRole("form", { name: "Send a chat message" });
  const messageInput = composer.getByRole("textbox", {
    name: "Message input",
  });
  const sendMessage = composer.getByRole("button", { name: "Send message" });
  await expect(sendMessage).toBeDisabled();
  await messageInput.fill("Keyboard accessibility check");
  await expect(sendMessage).toBeEnabled();

  await page.addScriptTag({ content: axe.source });
  expect(
    await page
      .locator("main")
      .first()
      .evaluate(async (element) => {
        const { axe } = window as unknown as { axe: typeof import("axe-core") };
        return (await axe.run(element)).violations.map(
          (violation) => violation.id,
        );
      }),
  ).toEqual([]);

  await page.setViewportSize({ width: 390, height: 844 });
  const openHistory = page.getByRole("button", { name: "Open chat history" });
  await openHistory.focus();
  await page.keyboard.press("Enter");
  const mobileDrawer = page.locator(".MuiDrawer-paper");
  await expect(mobileDrawer).toBeVisible();
  await expect(
    mobileDrawer.getByRole("button", { name: "Close Chat history" }),
  ).toBeVisible();
  expect(
    await mobileDrawer.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map((violation) => ({
        id: violation.id,
        targets: violation.nodes.map((node) => node.target),
      }));
    }),
  ).toEqual([]);
  await page.keyboard.press("Escape");
  await expect(mobileDrawer).toBeHidden();
  await expect(openHistory).toBeFocused();
});

test("dual-role users can switch views and keep the selected view after refresh", async ({
  context,
  page,
}) => {
  const activeView: "builder" | "reviewer" = "builder";
  await context.route("**/api/rbac/access", async (route) => {
    const reviewerView = activeView === "reviewer";
    await route.fulfill({
      json: {
        activeView,
        canSwitchReviewerView: true,
        email: reviewer.email,
        effectiveRole: reviewerView ? "skill_sme" : "owner",
        isReviewer: true,
        isSuperAdmin: false,
        ownership: reviewerView ? {} : { skill: ["skill-benefits"] },
        policies: {
          "chat:use": {
            allowed: true,
            filterByOwner: reviewerView,
            skillNames: ["Benefits advisor"],
          },
          "dashboard:read": {
            allowed: !reviewerView,
            filterByOwner: false,
            skillNames: [],
          },
        },
      },
    });
  });

  await page.goto("/");
  await expect(
    page.getByText("Dashboard", { exact: true }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: /Sam Reviewer/ }).click();
  await page.addScriptTag({ content: axe.source });
  expect(
    await page
      .locator("#studio-side-nav-user-popover-actions")
      .evaluate(async (element) => {
        const { axe } = window as unknown as { axe: typeof import("axe-core") };
        return (await axe.run(element)).violations.map((violation) => ({
          id: violation.id,
          targets: violation.nodes.map((node) => node.target),
        }));
      }),
  ).toEqual([]);
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-switch-to-reviewer.png" });
  }
  await page.getByRole("menuitem", { name: "Switch to Reviewer view" }).click();

  await expect(
    page.getByRole("region", { name: "Coworker skill chat" }),
  ).toBeVisible();
  await expect(page.getByText("Dashboard", { exact: true })).toBeHidden();

  await page.reload();
  await expect(
    page.getByRole("region", { name: "Coworker skill chat" }),
  ).toBeVisible();

  await page.getByRole("button", { name: /Sam Reviewer/ }).click();
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-switch-to-builder.png" });
  }
  await page.getByRole("menuitem", { name: "Switch to Builder view" }).click();
  await expect(
    page.getByText("Dashboard", { exact: true }).first(),
  ).toBeVisible();
});

test("validates Builder and SME chat across desktop screen sizes", async ({
  context,
  page,
}) => {
  const activeView: "builder" | "reviewer" = "builder";
  await context.route("**/api/rbac/access", async (route) => {
    const reviewerView = activeView === "reviewer";
    await route.fulfill({
      json: {
        activeView,
        canSwitchReviewerView: true,
        email: reviewer.email,
        effectiveRole: reviewerView ? "skill_sme" : "owner",
        isReviewer: true,
        isSuperAdmin: false,
        ownership: reviewerView ? {} : { skill: ["skill-benefits"] },
        policies: {
          "chat:use": {
            allowed: true,
            filterByOwner: reviewerView,
            skillNames: ["Benefits advisor"],
          },
        },
      },
    });
  });

  const viewports = [
    { label: "mac-13", width: 1440, height: 900 },
    { label: "mac-15", width: 1728, height: 1117 },
    { label: "large", width: 2560, height: 1440 },
  ] as const;

  await page.setViewportSize(viewports[0]);
  await page.goto("/play");
  const builderChat = page.getByRole("region", {
    name: "Coworker skill chat",
  });
  await expect(builderChat).toBeVisible();
  await page.getByRole("button", { name: "UK mileage reimbursement" }).click();
  await expect(page).toHaveURL(/\/thread\/thread-mileage$/);
  await expect(
    builderChat.getByRole("heading", { name: "UK mileage reimbursement" }),
  ).toBeVisible();
  await expect(
    builderChat.getByText("Thread ID: thread-mileage"),
  ).toBeVisible();

  await page.reload();
  await expect(
    builderChat.getByRole("heading", { name: "UK mileage reimbursement" }),
  ).toBeVisible();
  await expect(
    builderChat.getByText("Thread ID: thread-mileage"),
  ).toBeVisible();

  for (const viewport of viewports) {
    await page.setViewportSize(viewport);
    await expect(builderChat.getByText("Routed coworker skill")).toBeVisible();
    await expect(
      builderChat.getByRole("button", { name: "Thinking" }),
    ).toBeVisible();
    await expect(
      builderChat.getByText("Referenced from 1 source"),
    ).toBeVisible();
    await expect(
      builderChat.getByRole("textbox", { name: "Message input" }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: `/tmp/builder-chat-${viewport.label}.png`,
    });
  }

  await page.getByRole("button", { name: /Sam Reviewer/ }).click();
  await page.getByRole("menuitem", { name: "Switch to Reviewer view" }).click();

  const reviewerChat = page.getByRole("region", {
    name: "Coworker skill chat",
  });
  await expect(reviewerChat).toBeVisible();
  await page.getByRole("button", { name: "UK mileage reimbursement" }).click();
  await expect(
    reviewerChat.getByRole("heading", { name: "UK mileage reimbursement" }),
  ).toBeVisible();
  await page.addScriptTag({ content: axe.source });

  for (const viewport of viewports) {
    await page.setViewportSize(viewport);
    await expect(reviewerChat.getByText("Routed coworker skill")).toBeVisible();
    await expect(reviewerChat.getByText("Benefits advisor +3")).toBeVisible();
    await expect(
      reviewerChat.getByRole("button", { name: "Thinking" }),
    ).toBeVisible();
    await reviewerChat.getByRole("button", { name: "1 source" }).hover();
    await expect(page.getByText("UK T&E Policy")).toBeVisible();
    await expect(
      reviewerChat.getByRole("group", { name: "Response feedback" }),
    ).toBeVisible();
    await expect(
      reviewerChat.getByRole("textbox", { name: "Message input" }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    expect(
      await reviewerChat.evaluate(async (element) => {
        const { axe } = window as unknown as { axe: typeof import("axe-core") };
        return (await axe.run(element)).violations.map(
          (violation) => violation.id,
        );
      }),
    ).toEqual([]);
    await page.screenshot({
      path: `/tmp/sme-chat-${viewport.label}.png`,
    });
  }
});

test("keeps chat working from Reviewer to Builder to Super Admin", async ({
  context,
  page,
}) => {
  type RoleState = "reviewer" | "builder" | "super-admin";
  let roleState: RoleState = "reviewer";

  await context.route("**/api/rbac/access", async (route) => {
    const isReviewerView = roleState === "reviewer";
    const isSuperAdmin = roleState === "super-admin";
    await route.fulfill({
      json: {
        activeView: isReviewerView ? "reviewer" : "builder",
        assumption: isSuperAdmin
          ? null
          : {
              active: true,
              role: isReviewerView ? "skill_sme" : "owner",
              expiresAt: "2099-01-01T00:00:00Z",
            },
        canAssumeRole: true,
        canSwitchReviewerView: !isSuperAdmin,
        email: reviewer.email,
        effectiveRole: isReviewerView
          ? "skill_sme"
          : isSuperAdmin
            ? "super_admin"
            : "owner",
        isReviewer: !isSuperAdmin,
        isSuperAdmin,
        ownership: roleState === "builder" ? { skill: ["skill-benefits"] } : {},
        policies: {
          "chat:use": {
            allowed: true,
            filterByOwner: isReviewerView,
            skillNames: ["Benefits advisor"],
          },
        },
      },
    });
  });
  await context.route("**/api/**/rbac/role-assumption", async (route) => {
    if (route.request().method() === "DELETE") roleState = "super-admin";
    await route.fulfill({ status: 204, body: "" });
  });

  await page.setViewportSize({ width: 1728, height: 1117 });
  await page.goto("/thread/thread-mileage");

  const validateChat = async () => {
    const chat = page.getByRole("region", { name: "Coworker skill chat" });
    await expect(chat).toBeVisible();
    await expect(
      chat.getByRole("heading", { name: "UK mileage reimbursement" }),
    ).toBeVisible();
    await expect(chat.getByText("Thread ID: thread-mileage")).toBeVisible();
    await expect(chat.getByText("Routed coworker skill")).toBeVisible();
    await expect(chat.getByRole("button", { name: "Thinking" })).toBeVisible();
    await expect(
      chat.getByText("The UK mileage rate is 45 pence per mile", {
        exact: false,
      }),
    ).toBeVisible();
    await expect(
      chat.getByRole("textbox", { name: "Message input" }),
    ).toBeVisible();
    await page.addScriptTag({ content: axe.source });
    expect(
      await chat.evaluate(async (element) => {
        const { axe } = window as unknown as { axe: typeof import("axe-core") };
        return (await axe.run(element)).violations.map(
          (violation) => violation.id,
        );
      }),
    ).toEqual([]);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
  };

  await validateChat();
  await page.screenshot({ path: "/tmp/chat-role-reviewer.png" });

  await page.getByRole("button", { name: /Sam Reviewer/ }).click();
  await page.getByRole("menuitem", { name: "Switch to Builder view" }).click();
  await expect(page).toHaveURL(/\/thread\/thread-mileage$/);
  await validateChat();
  await expect(
    page.getByText("Acting as Owner", { exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: "/tmp/chat-role-builder.png" });

  await page.getByRole("button", { name: /Sam Reviewer/ }).click();
  await page.getByRole("menuitem", { name: "Return to Super Admin" }).click();
  await expect(page).toHaveURL(/\/thread\/thread-mileage$/);
  await validateChat();
  await expect(
    page.getByText("Super Admin", { exact: true }).first(),
  ).toBeVisible();
  await page.screenshot({ path: "/tmp/chat-role-super-admin.png" });
});

for (const login of [
  {
    label: "SME",
    access: {
      activeView: "reviewer" as const,
      canAssumeRole: false,
      canSwitchReviewerView: false,
      effectiveRole: "skill_sme",
      isReviewer: true,
      isSuperAdmin: false,
      ownership: {},
    },
  },
  {
    label: "Builder",
    access: {
      activeView: "builder" as const,
      canAssumeRole: false,
      canSwitchReviewerView: false,
      effectiveRole: "owner",
      isReviewer: false,
      isSuperAdmin: false,
      ownership: { skill: ["skill-benefits"] },
    },
  },
  {
    label: "Super Admin",
    access: {
      activeView: "builder" as const,
      canAssumeRole: true,
      canSwitchReviewerView: false,
      effectiveRole: "super_admin",
      isReviewer: false,
      isSuperAdmin: true,
      ownership: {},
    },
  },
] as const) {
  test(`validates chat in a separate ${login.label} login session`, async ({
    context,
    page,
  }) => {
    await context.route("**/api/rbac/access", async (route) => {
      await route.fulfill({
        json: {
          ...login.access,
          email: reviewer.email,
          policies: {
            "chat:use": {
              allowed: true,
              filterByOwner: login.label === "Builder",
              skillNames: ["Benefits advisor"],
            },
          },
        },
      });
    });

    await page.setViewportSize({ width: 1728, height: 1117 });
    await page.goto("/thread/thread-mileage");

    const chat = page.getByRole("region", { name: "Coworker skill chat" });
    await expect(chat).toBeVisible();
    await expect(page).toHaveURL(/\/thread\/thread-mileage$/);
    await expect(
      chat.getByRole("heading", { name: "UK mileage reimbursement" }),
    ).toBeVisible();
    await expect(chat.getByText("Thread ID: thread-mileage")).toBeVisible();
    await expect(chat.getByText("Routed coworker skill")).toBeVisible();
    await expect(chat.getByText("Benefits advisor +3")).toBeVisible();
    await expect(chat.getByRole("button", { name: "Thinking" })).toBeVisible();
    await expect(
      chat.getByText("The UK mileage rate is 45 pence per mile", {
        exact: false,
      }),
    ).toBeVisible();
    await expect(
      chat.getByRole("textbox", { name: "Message input" }),
    ).toBeVisible();
    await expect(
      chat.getByRole("group", { name: "Response feedback" }),
    ).toBeVisible();

    if (login.label === "SME") {
      await expect(
        page.getByRole("navigation", { name: "Chat history" }),
      ).toBeVisible();
      await expect(page.getByText("Dashboard", { exact: true })).toBeHidden();
      await expect(chat.getByText("Referenced from 1 source")).toBeVisible();
      await expect(page.getByText("Reviewer", { exact: true })).toBeVisible();
    } else {
      await expect(
        page.getByText("Dashboard", { exact: true }).first(),
      ).toBeVisible();
      await expect(chat.getByText("Referenced from 1 source")).toBeVisible();
      await expect(
        page
          .getByText(login.label === "Builder" ? "Owner" : "Super Admin", {
            exact: true,
          })
          .first(),
      ).toBeVisible();
    }

    await page.addScriptTag({ content: axe.source });
    expect(
      await chat.evaluate(async (element) => {
        const { axe } = window as unknown as { axe: typeof import("axe-core") };
        return (await axe.run(element)).violations.map(
          (violation) => violation.id,
        );
      }),
    ).toEqual([]);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);

    await page.screenshot({
      path: `/tmp/chat-login-${login.label.toLowerCase().replaceAll(" ", "-")}.png`,
    });
  });
}

test("local Super Admin can assume Skill SME chat and return", async ({
  context,
  page,
}) => {
  let assumedSkillSme = false;
  await context.route("**/api/rbac/access", async (route) => {
    await route.fulfill({
      json: {
        activeView: "builder",
        assumption: assumedSkillSme
          ? {
              active: true,
              role: "skill_sme",
              expiresAt: "2099-01-01T00:00:00Z",
            }
          : null,
        canAssumeRole: true,
        canSwitchReviewerView: false,
        email: reviewer.email,
        effectiveRole: assumedSkillSme ? "skill_sme" : "super_admin",
        isReviewer: false,
        isSuperAdmin: !assumedSkillSme,
        ownership: {},
        policies: {
          "chat:use": {
            allowed: true,
            filterByOwner: false,
            skillNames: ["Benefits advisor"],
          },
        },
      },
    });
  });
  await context.route("**/api/**/rbac/role-assumption", async (route) => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toEqual({ role: "skill_sme" });
      assumedSkillSme = true;
      await route.fulfill({
        status: 200,
        json: {
          active: true,
          role: "skill_sme",
          expiresAt: "2099-01-01T00:00:00Z",
        },
      });
      return;
    }
    assumedSkillSme = false;
    await route.fulfill({ status: 204, body: "" });
  });

  await page.setViewportSize({ width: 1728, height: 1117 });
  await page.goto("/play");
  await expect(
    page.getByText("Super Admin", { exact: true }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: /Sam Reviewer/ }).click();
  await page.getByRole("menuitem", { name: "Assume role..." }).click();
  const dialog = page.getByRole("dialog", { name: "Assume a role" });
  await dialog.getByRole("radio", { name: "Skill SME" }).click();
  await dialog.getByRole("button", { name: "Assume role" }).click();

  const reviewerChat = page.getByRole("region", {
    name: "Coworker skill chat",
  });
  await expect(reviewerChat).toBeVisible();
  await expect(page).toHaveURL(/\/$/);
  await expect(
    page.getByRole("navigation", { name: "Chat history" }),
  ).toBeVisible();
  await expect(page.getByText("Dashboard", { exact: true })).toBeHidden();
  await expect(
    page.getByText("Acting as Skill SME", { exact: true }),
  ).toBeVisible();

  await page.getByRole("button", { name: /Sam Reviewer/ }).click();
  await page.getByRole("menuitem", { name: "Return to Super Admin" }).click();
  await expect(
    page.getByText("Dashboard", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    page.getByText("Super Admin", { exact: true }).first(),
  ).toBeVisible();
});

test("offers every active coworker skill for misrouted feedback", async ({
  page,
}) => {
  let submittedFeedback: Record<string, unknown> | null = null;
  await page.route("**/api/studio/eval/feedback", async (route) => {
    submittedFeedback = route.request().postDataJSON() as Record<
      string,
      unknown
    >;
    await route.fulfill({
      json: {
        feedback_id: "feedback-misroute-1",
        created_at: "2026-10-28T10:47:00Z",
      },
    });
  });
  await page.setViewportSize({ width: 1280, height: 600 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await page.getByRole("button", { name: "UK mileage reimbursement" }).click();

  await page.getByRole("button", { name: "Thumbs down" }).click();
  const feedbackDialog = page.getByRole("dialog", {
    name: "Report a problem",
  });
  const misroutedReason = feedbackDialog.getByRole("radio", {
    name: "Misrouted to wrong coworker skill",
  });
  await expect(feedbackDialog).toBeVisible();
  const closeFeedback = feedbackDialog.getByRole("button", {
    name: "Close report a problem",
  });
  await expect(closeFeedback).toBeVisible();
  await closeFeedback.focus();
  await page.keyboard.press("Enter");
  await expect(feedbackDialog).toBeHidden();
  await expect(page.getByRole("button", { name: "Thumbs down" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(feedbackDialog).toBeVisible();
  await misroutedReason.click();
  await expect(misroutedReason).toHaveAttribute("aria-checked", "true");
  await expect(feedbackDialog.getByText("Actual agent")).toBeVisible();
  await expect(feedbackDialog.getByRole("strong")).toHaveText(
    "Benefits advisor",
  );

  await page.addScriptTag({ content: axe.source });
  expect(
    await feedbackDialog.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map((violation) => ({
        id: violation.id,
        targets: violation.nodes.map((node) => node.target),
      }));
    }),
  ).toEqual([]);

  const correctSkillPicker = feedbackDialog.getByRole("button", {
    name: /^Correct skill/,
  });
  await correctSkillPicker.focus();
  await page.keyboard.press("Enter");
  await expect(correctSkillPicker).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Search expected agents")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(correctSkillPicker).toHaveAttribute("aria-expanded", "false");
  await page.keyboard.press("Escape");
  await expect(feedbackDialog).toBeHidden();

  await page.getByRole("button", { name: "Thumbs down" }).click();
  await feedbackDialog
    .getByRole("radio", { name: "Misrouted to wrong coworker skill" })
    .click();
  await correctSkillPicker.click();
  const firstAgentOption = page.getByRole("option", {
    name: "Benefits advisor",
  });
  const secondAgentOption = page.getByRole("option", {
    name: "Compliance & ethics",
  });
  const firstAgentOptionBox = await firstAgentOption.boundingBox();
  const secondAgentOptionBox = await secondAgentOption.boundingBox();
  expect(firstAgentOptionBox!.x).toBeCloseTo(secondAgentOptionBox!.x, 0);
  expect(secondAgentOptionBox!.y).toBeGreaterThan(
    firstAgentOptionBox!.y + firstAgentOptionBox!.height - 1,
  );
  expect(firstAgentOptionBox!.width).toBeCloseTo(
    secondAgentOptionBox!.width,
    0,
  );
  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-agent-dropdown.png" });
  }
  await page.getByRole("option", { name: "Benefits advisor" }).click();
  await expect(
    feedbackDialog.getByText(
      "Correct skill must be different from the actual skill.",
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Send feedback" }),
  ).toBeDisabled();

  await correctSkillPicker.click();
  await page.getByLabel("Search expected agents").fill("Compliance");
  await expect(
    page.getByRole("option", { name: "Compliance & ethics" }),
  ).toBeVisible();
  await expect(
    page.getByRole("option", { name: "Benefits advisor" }),
  ).toBeHidden();

  await page.getByRole("option", { name: "Compliance & ethics" }).click();
  const sendFeedback = page.getByRole("button", { name: "Send feedback" });
  await expect(sendFeedback).toBeEnabled();
  const sendButtonBox = await sendFeedback.boundingBox();
  expect(sendButtonBox).not.toBeNull();
  expect(sendButtonBox!.y + sendButtonBox!.height).toBeLessThanOrEqual(592);

  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-feedback.png" });
  }

  await page.setViewportSize({ width: 390, height: 844 });
  const mobileDialogBox = await feedbackDialog.boundingBox();
  expect(mobileDialogBox).not.toBeNull();
  expect(mobileDialogBox!.x).toBeGreaterThanOrEqual(8);
  expect(mobileDialogBox!.x + mobileDialogBox!.width).toBeLessThanOrEqual(382);
  expect(mobileDialogBox!.y).toBeGreaterThanOrEqual(8);
  expect(mobileDialogBox!.y + mobileDialogBox!.height).toBeLessThanOrEqual(837);
  await expect(sendFeedback).toBeVisible();

  if (process.env.CAPTURE_VISUAL === "1") {
    await page.screenshot({ path: "/tmp/sme-chat-feedback-mobile.png" });
  }

  await sendFeedback.click();
  await expect(feedbackDialog).toBeHidden();
  expect(submittedFeedback).toMatchObject({
    category: "misrouted",
    correct_skill_id: "skill-compliance",
    helpful: false,
    routed_skill_id: "skill-benefits",
  });
});
