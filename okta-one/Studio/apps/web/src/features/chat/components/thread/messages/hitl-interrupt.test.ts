import { interruptToHitlApproval } from "./hitl-interrupt";

describe("interruptToHitlApproval", () => {
  it("maps a clarification interrupt's question into summary when there is no explicit summary", () => {
    const approval = interruptToHitlApproval({
      type: "clarification",
      question: "Which policy are you asking about?",
    });

    expect(approval).toEqual({
      type: "clarification",
      title: "",
      summary: "Which policy are you asking about?",
      decisions: [],
      form: null,
    });
  });

  it("prefers an explicit summary over the question when both are present", () => {
    const approval = interruptToHitlApproval({
      type: "tool_approval",
      title: "Review action",
      summary: "Approve sending this email?",
      question: "ignored",
      decisions: ["approve", "reject"],
    });

    expect(approval).toEqual({
      type: "tool_approval",
      title: "Review action",
      summary: "Approve sending this email?",
      decisions: ["approve", "reject"],
      form: null,
    });
  });

  it("passes through a structured form unchanged", () => {
    const form = {
      title: "A few more details",
      fields: [
        {
          id: "q1",
          component_type: "input_text",
          label: "Which environment?",
          required: true,
        },
      ],
      actions: [{ id: "submit", label: "Complete", action: "submit" }],
    };

    const approval = interruptToHitlApproval({
      type: "ask_user",
      question: "Which environment?",
      form,
    });

    expect(approval.form).toEqual(form);
  });

  it("defaults type to ask_user and tolerates a payload with no recognizable fields", () => {
    const approval = interruptToHitlApproval({});

    expect(approval).toEqual({
      type: "ask_user",
      title: "",
      summary: "",
      decisions: [],
      form: null,
    });
  });

  it("ignores a malformed decisions field instead of throwing", () => {
    const approval = interruptToHitlApproval({
      type: "tool_approval",
      decisions: "approve,reject",
    });

    expect(approval.decisions).toEqual([]);
  });
});
