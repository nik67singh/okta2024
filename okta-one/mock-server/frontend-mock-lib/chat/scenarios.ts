import { HitlForm } from '../types';

export interface MockInterrupt {
  type: string;
  prompt: string;
  decisions: string[];
  tool_name?: string | null;
  title?: string | null;
  summary?: string | null;
  form?: HitlForm | null;
}

export interface MockScenario {
  /** Lowercase substrings. First scenario with any matching trigger wins. */
  triggers: string[];
  /** Shown verbatim in the fallback "here's what you can ask" list. */
  example: string;
  interrupt: MockInterrupt;
}

// Canned HITL scenarios, selected by keyword match on the message.
export const SCENARIOS: MockScenario[] = [
  {
    triggers: ["laptop", "hardware", "broken screen"],
    example: "My laptop screen is broken",
    interrupt: {
      type: "tool_approval",
      prompt:
        "Before I proceed with your request, I need your approval:\n\n> Raise a hardware support ticket for broken laptop screen\n\nReply *approve* to continue or *reject* to cancel.",
      decisions: ["approve", "reject"],
      tool_name: "create_incident",
      title: "Create Hardware Incident",
      summary: "Filing a hardware ticket for a broken laptop screen.",
      form: {
        title: "Create Hardware Incident",
        description: "**Review required**\n\nDoes the ticket look correct?",
        readonly: true,
        fields: [
          {
            id: "submitted_summary",
            component_type: "markdown",
            label: "Submitted summary",
            value:
              "- **Who is this request for?:** Mock User\n- **Category:** Hardware\n- **How can we assist you?:** Broken laptop screen - requesting a replacement.",
            readonly: true,
          },
        ],
        actions: [
          {
            id: "reject",
            label: "Cancel",
            action: "reject",
            variant: "floating",
          },
          {
            id: "approve",
            label: "Submit",
            action: "approve",
            variant: "primary",
          },
        ],
      },
    },
  },
  {
    triggers: ["bonus", "corporate bonus"],
    example: "When will my annual corporate bonus be paid out?",
    interrupt: {
      type: "tool_approval",
      prompt:
        "Before I proceed with your request, I need your approval:\n\n> Raise a request for annual corporate bonus question\n\nReply *approve* to continue or *reject* to cancel.",
      decisions: ["approve", "reject"],
      tool_name: "create_hr_case",
      title: "Annual corporate bonus",
      summary: "Filing an HR case about your annual corporate bonus.",
      form: {
        title: "Annual corporate bonus",
        description: "**Review required**\n\nDoes the ticket look correct?",
        readonly: true,
        fields: [
          {
            id: "submitted_summary",
            component_type: "markdown",
            label: "Submitted summary",
            value:
              "- **Who is this request for?:** Mock User\n- **What is your question in regards to?:** Bonus pay\n- **How can we assist you?:** When will my annual corporate bonus be paid out, and will it be included in my regular salary deposit?",
            readonly: true,
          },
        ],
        actions: [
          {
            id: "reject",
            label: "Cancel",
            action: "reject",
            variant: "floating",
          },
          {
            id: "approve",
            label: "Submit",
            action: "approve",
            variant: "primary",
          },
        ],
      },
    },
  },
  {
    triggers: ["deploy", "environment", "region"],
    example: "I need to deploy to a new environment",
    interrupt: {
      type: "ask_user",
      prompt: "1. Which environment?\n2. Which region?",
      decisions: [],
      form: {
        title: "A few more details",
        description:
          "**Please answer the details below**\n\n- Which environment?\n- Which region?",
        readonly: false,
        fields: [
          {
            id: "q1",
            component_type: "input_text",
            label: "Which environment?",
            required: true,
          },
          {
            id: "q2",
            component_type: "select",
            label: "Which region?",
            required: true,
            options: [
              { label: "US East", value: "us-east" },
              { label: "US West", value: "us-west" },
              { label: "EU", value: "eu" },
            ],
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
  {
    triggers: ["help", "question", "assist", "support"],
    example: "I need help with benefits enrollment",
    interrupt: {
      type: "ask_user",
      prompt: "What is your question in regards to?",
      decisions: [],
      form: {
        title: "A few more details",
        description:
          "**Please answer the details below**\n\n- What is your question in regards to?\n- How can we assist you?",
        readonly: false,
        fields: [
          {
            id: "q1",
            component_type: "select",
            label: "What is your question in regards to?",
            required: true,
            options: [
              { label: "Bonus pay", value: "bonus_pay" },
              { label: "PTO balance", value: "pto" },
              { label: "Benefits enrollment", value: "benefits" },
            ],
          },
          {
            id: "q2",
            component_type: "input_textarea",
            label: "How can we assist you?",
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
  {
    triggers: ["value mapping", "lookup mapping", "multiselect mapping"],
    example: "Please run value mapping check",
    interrupt: {
      type: "ask_user",
      prompt: "Select a requester and accessories",
      decisions: [],
      form: {
        title: "Value mapping check",
        description:
          "**Choose the values below**\n\n- Select a requester\n- Select any accessories\n- Submit to continue",
        readonly: false,
        fields: [
          {
            id: "requested_for",
            component_type: "lookup",
            label: "Requested for",
            required: true,
            options: [
              { label: "Mock User", value: "mock-user" },
              { label: "Dana Ing", value: "dana" },
            ],
          },
          {
            id: "accessories",
            component_type: "multi_select",
            label: "Accessories needed",
            required: true,
            options: [
              { label: "Docking station", value: "dock" },
              { label: "Mouse", value: "mouse" },
            ],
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
  {
    // Covers every component_type the other scenarios don't: toggle, checkbox,
    // date_picker, lookup, multi_select, file_upload, info_banner.
    triggers: ["equipment", "new hire", "onboarding"],
    example: "I need to request equipment for a new hire",
    interrupt: {
      type: "ask_user",
      prompt: "Equipment request details",
      decisions: [],
      form: {
        title: "Equipment request",
        description:
          "**Complete the request form**\n\nFill out the details below to request new equipment.",
        readonly: false,
        fields: [
          {
            id: "notice",
            component_type: "info_banner",
            label: "Heads up",
            value: "Standard equipment ships within 3 business days.",
          },
          {
            id: "requested_for",
            component_type: "lookup",
            label: "Requested for",
            required: true,
            options: [
              { label: "Carol Cline", value: "carol" },
              { label: "Dana Ing", value: "dana" },
              { label: "Mock User", value: "mock-user" },
            ],
          },
          {
            id: "equipment_type",
            component_type: "select",
            label: "Equipment type",
            required: true,
            options: [
              { label: "Laptop", value: "laptop" },
              { label: "Monitor", value: "monitor" },
              { label: "Headset", value: "headset" },
            ],
          },
          {
            id: "business_justification",
            component_type: "input_text",
            label: "Business justification",
            required: true,
          },
          {
            id: "accessories",
            component_type: "multi_select",
            label: "Accessories needed",
            options: [
              { label: "Docking station", value: "dock" },
              { label: "Mouse", value: "mouse" },
              { label: "Webcam", value: "webcam" },
            ],
          },
          {
            id: "is_urgent",
            component_type: "toggle",
            label: "Is this urgent?",
          },
          {
            id: "confirm_policy",
            component_type: "checkbox",
            label: "I confirm this request follows the equipment policy",
            required: true,
          },
          {
            id: "needed_by",
            component_type: "date_picker",
            label: "Needed by",
            required: true,
          },
          {
            id: "approval_doc",
            component_type: "file_upload",
            label: "Attach manager approval (optional)",
          },
          {
            id: "notes",
            component_type: "input_textarea",
            label: "Additional notes",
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
];
