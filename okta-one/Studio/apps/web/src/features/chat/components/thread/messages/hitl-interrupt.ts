import { type HitlApproval } from "@okta-one/conversation";
import type { ChatInterruptValue } from "@/features/chat/components/thread/chat-timeline";

/** Maps the agent's raw `interrupt()` payload (see
 * backend/agent/agent_core/graph/nodes/human_input.py) onto the
 * `HitlApproval` shape `HitlFormCard` already understands — the same mapping
 * the main chat app performs in `Conversation.tsx` for its own `hitl` field. */
export function interruptToHitlApproval(
  interrupt: NonNullable<ChatInterruptValue>,
): HitlApproval {
  const type = typeof interrupt.type === "string" ? interrupt.type : "ask_user";
  return {
    type,
    title: typeof interrupt.title === "string" ? interrupt.title : "",
    summary:
      typeof interrupt.summary === "string"
        ? interrupt.summary
        : typeof interrupt.question === "string"
          ? interrupt.question
          : "",
    decisions: Array.isArray(interrupt.decisions)
      ? (interrupt.decisions as string[])
      : [],
    form: (interrupt.form as HitlApproval["form"]) ?? null,
  };
}
