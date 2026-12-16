import { TitleStatus, Message } from '../types';

export interface MockRecentThreadFixture {
  id: string;
  title: string;
  title_status: TitleStatus;
  created_at: string;
  messages: Message[];
}

// Mirrors the `/api/recents?limit=20&offset=...` data shape observed in UAT,
// but keeps local mock history intentionally small.
export const RECENT_THREAD_FIXTURES: MockRecentThreadFixture[] = [
  {
    id: "mock-uat-thread-001",
    title: "What is okta one",
    title_status: "ready",
    created_at: "2026-07-15T09:31:09.257363+00:00",
    messages: [
      {
        id: "mock-uat-thread-001-human-1",
        role: "human",
        content: "What is okta one?",
        timestamp: "2026-07-15T09:31:09.257363+00:00",
      },
      {
        id: "mock-uat-thread-001-ai-1",
        role: "ai",
        content:
          "Okta One is a workplace assistant experience for finding information, taking supported actions, and continuing previous conversations from one place.",
        timestamp: "2026-07-15T09:31:13.257363+00:00",
        thinking_steps: [
          { node: "mock", text: "Reading your question" },
          { node: "mock", text: "Summarizing Okta One capabilities" },
        ],
      },
    ],
  },
  {
    id: "mock-uat-thread-002",
    title: "Broken Laptop Screen Ticket",
    title_status: "ready",
    created_at: "2026-07-15T09:13:28.615509+00:00",
    messages: [
      {
        id: "mock-uat-thread-002-human-1",
        role: "human",
        content: "My laptop screen is broken. Can you raise an IT ticket?",
        timestamp: "2026-07-15T09:13:28.615509+00:00",
      },
      {
        id: "mock-uat-thread-002-ai-1",
        role: "ai",
        content:
          "Sure, I can help with that. Here's the ticket I prepared for review.",
        timestamp: "2026-07-15T09:13:33.615509+00:00",
        thinking_steps: [
          { node: "mock", text: "Reviewing your request" },
          { node: "mock", text: "Preparing action details" },
          { node: "mock", text: "Waiting for your approval" },
        ],
      },
      {
        id: "mock-uat-thread-002-human-2",
        role: "human",
        content: "It is for me, and I am in the Bengaluru office.",
        timestamp: "2026-07-15T09:13:40.615509+00:00",
      },
      {
        id: "mock-uat-thread-002-ai-2",
        role: "ai",
        content:
          "Thanks, I added your location and prepared the incident details. Please review before I submit it.",
        timestamp: "2026-07-15T09:13:45.615509+00:00",
        thinking_steps: [
          { node: "mock", text: "Reading the additional details" },
          { node: "mock", text: "Updating the ticket draft" },
        ],
        hitl: {
          type: "ask_user",
          title: "Create Hardware Incident",
          summary:
            "Review the hardware ticket details before submitting the request.",
          decisions: [],
          form: {
            title: "Create Hardware Incident",
            description: "Please review and edit as needed.",
            readonly: false,
            fields: [
              {
                id: "requested_for",
                component_type: "input_text",
                label: "Who is this request for?",
                value: "Mock User",
                readonly: true,
              },
              {
                id: "category",
                component_type: "select",
                label: "Category",
                value: "hardware",
                readonly: false,
                required: true,
                options: [
                  { label: "Hardware", value: "hardware" },
                  { label: "Software", value: "software" },
                ],
              },
              {
                id: "location",
                component_type: "input_text",
                label: "Location",
                value: "Bengaluru office",
                readonly: false,
                required: true,
              },
              {
                id: "short_description",
                component_type: "input_textarea",
                label: "How can we assist you?",
                value: "Broken laptop screen - requesting a replacement.",
                readonly: false,
                required: true,
              },
            ],
            actions: [
              {
                id: "cancel",
                label: "Cancel",
                action: "cancel",
                variant: "floating",
              },
              {
                id: "submit",
                label: "Continue",
                action: "submit",
                variant: "secondary",
              },
            ],
          },
        },
      },
    ],
  },
  {
    id: "mock-uat-thread-003",
    title: "Okta Training Completion Issue",
    title_status: "ready",
    created_at: "2026-07-14T13:31:15.744447+00:00",
    messages: [
      {
        id: "mock-uat-thread-003-human-1",
        role: "human",
        content: "I completed training but it still shows incomplete.",
        timestamp: "2026-07-14T13:31:15.744447+00:00",
      },
      {
        id: "mock-uat-thread-003-ai-1",
        role: "ai",
        content:
          "I would first check whether the training platform sync has completed, then confirm whether the course completion record has reached the employee profile.",
        timestamp: "2026-07-14T13:31:20.744447+00:00",
        thinking_steps: [
          { node: "mock", text: "Reading the training issue" },
          { node: "mock", text: "Checking likely sync timing" },
        ],
      },
    ],
  },
  {
    id: "mock-editable-hitl-persistence",
    title: "Editable HITL Persistence",
    title_status: "ready",
    created_at: "2026-07-13T10:00:00.000000+00:00",
    messages: [
      {
        id: "mock-editable-persist-human-1",
        role: "human",
        content: "My laptop screen is broken. Can you raise an IT ticket?",
        timestamp: "2026-07-13T10:00:00.000000+00:00",
      },
      {
        id: "mock-editable-persist-ai-1",
        role: "ai",
        content:
          "Thanks, I prepared the incident details. Please review before I submit it.",
        timestamp: "2026-07-13T10:00:05.000000+00:00",
        thinking_steps: [
          { node: "mock", text: "Reading the additional details" },
          { node: "mock", text: "Updating the ticket draft" },
        ],
        hitl: {
          type: "ask_user",
          title: "Create Hardware Incident",
          summary:
            "Review the hardware ticket details before submitting the request.",
          decisions: [],
          form: {
            title: "Create Hardware Incident",
            description: "Please review and edit as needed.",
            readonly: false,
            fields: [
              {
                id: "requested_for",
                component_type: "input_text",
                label: "Who is this request for?",
                value: "Mock User",
                readonly: true,
              },
              {
                id: "category",
                component_type: "select",
                label: "Category",
                value: "hardware",
                readonly: false,
                required: true,
                options: [
                  { label: "Hardware", value: "hardware" },
                  { label: "Software", value: "software" },
                ],
              },
              {
                id: "location",
                component_type: "input_text",
                label: "Location",
                value: "Bengaluru office",
                readonly: false,
                required: true,
              },
              {
                id: "short_description",
                component_type: "input_textarea",
                label: "How can we assist you?",
                value: "Broken laptop screen - requesting a replacement.",
                readonly: false,
                required: true,
              },
            ],
            actions: [
              {
                id: "cancel",
                label: "Cancel",
                action: "cancel",
                variant: "floating",
              },
              {
                id: "submit",
                label: "Complete",
                action: "submit",
                variant: "secondary",
              },
            ],
          },
        },
      },
      {
        id: "mock-editable-persist-human-2",
        role: "human",
        content:
          "Backend custom form summary: hardware ticket for Mock User at Bengaluru office.",
        timestamp: "2026-07-13T10:00:12.000000+00:00",
      },
      {
        id: "mock-editable-persist-ai-2",
        role: "ai",
        content:
          "The hardware incident draft was submitted with the updated location and issue details.",
        timestamp: "2026-07-13T10:00:18.000000+00:00",
        thinking_steps: [
          { node: "mock", text: "Reading the submitted details" },
          { node: "mock", text: "Preparing the follow-up" },
        ],
      },
    ],
  },
  {
    id: "mock-uat-thread-004",
    title: "Broken Laptop Screen Ticket",
    title_status: "ready",
    created_at: "2026-07-14T12:30:36.731859+00:00",
    messages: [
      {
        id: "mock-uat-thread-004-human-1",
        role: "human",
        content: "My screen flickers after login.",
        timestamp: "2026-07-14T12:30:36.731859+00:00",
      },
      {
        id: "mock-uat-thread-004-ai-1",
        role: "ai",
        content:
          "That sounds like a display or driver issue. I can help prepare a hardware support ticket with the symptoms and device details.",
        timestamp: "2026-07-14T12:30:40.731859+00:00",
        thinking_steps: [
          { node: "mock", text: "Classifying the support request" },
          { node: "mock", text: "Drafting the next step" },
        ],
      },
    ],
  },
  {
    id: "mock-uat-thread-005",
    title: "Security Training Options",
    title_status: "ready",
    created_at: "2026-07-14T04:42:37.972704+00:00",
    messages: [
      {
        id: "mock-uat-thread-005-human-1",
        role: "human",
        content: "Where can I find security training options?",
        timestamp: "2026-07-14T04:42:37.972704+00:00",
      },
      {
        id: "mock-uat-thread-005-ai-1",
        role: "ai",
        content:
          "You can look for required and optional security trainings in the learning portal. If a required course is missing, check with your manager or the training owner.",
        timestamp: "2026-07-14T04:42:42.972704+00:00",
        thinking_steps: [
          { node: "mock", text: "Reading your training question" },
          { node: "mock", text: "Preparing guidance" },
        ],
      },
    ],
  },
  {
    id: "mock-legacy-hitl-submitted",
    title: "Legacy Hardware Approval",
    title_status: "ready",
    created_at: "2026-07-13T08:59:04.000000+00:00",
    messages: [
      {
        id: "mock-legacy-hitl-human-1",
        role: "human",
        content: "My laptop screen is blank. Please raise a ticket.",
        timestamp: "2026-07-13T08:58:59.000000+00:00",
      },
      {
        id: "mock-legacy-hitl-ai-1",
        role: "ai",
        content:
          "Please review and approve this action:\n\n- Action: Raise hardware support request\n- Employee: Uthaiah BB\n- Issue: Laptop blank screen\n- Location: Bengaluru (Office)\n- Department: BT Engineering Services\n\nReply **approve** to continue or **reject** to cancel.",
        timestamp: "2026-07-13T08:59:04.000000+00:00",
        thinking_steps: null,
        source_list: null,
        hitl: {
          type: "tool_approval",
          title: "Raise hardware support request",
          summary:
            "Raise an IT support request for Uthaiah BB regarding a blank screen issue on their laptop in Bengaluru office.",
          decisions: ["approve", "reject"],
        },
        feedback: null,
      },
      {
        id: "mock-legacy-hitl-human-2",
        role: "human",
        content: "approve",
        timestamp: "2026-07-13T08:59:18.000000+00:00",
      },
      {
        id: "mock-legacy-hitl-ai-2",
        role: "ai",
        content:
          "Done - I've submitted the hardware support request. You'll hear back once it's processed.",
        timestamp: "2026-07-13T08:59:23.000000+00:00",
        thinking_steps: [
          { node: "mock", text: "Reading your approval" },
          { node: "mock", text: "Submitting the request" },
        ],
      },
    ],
  },
];
