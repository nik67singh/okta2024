import { ChatMode } from "@/types/chat-mode";

export const MOCK_GREETINGS: Record<string, string> = {
  "single-skill":
    "Hello! I'm a preview of the Single Skill chat mode. In this mode, you'll be able to chat with a focused skill — for example, password resets, account lookups, or policy questions. This feature is coming soon.",
  "skill-group":
    "Hello! I'm a preview of the Skill Group chat mode. In this mode, you'll be able to chat with a coordinated group of skills that work together — for example, an IT helpdesk bundle handling tickets, access requests, and FAQs. This feature is coming soon.",
};

export const MOCK_RESPONSES: Record<string, string[]> = {
  "single-skill": [
    "That's a great question! In the full version, this skill will use its configured tools and knowledge base to answer. For now, this is a preview response.",
    "I understand your request. When this feature is live, the skill will process your input through its trained model and tools. Stay tuned!",
    "Thanks for trying the Single Skill preview! The production version will be much more capable, with access to real tools and data sources.",
  ],
  "skill-group": [
    "Good question! In the full version, the skill group will route your query to the most relevant skill in the group. For now, this is a preview response.",
    "I see what you're asking. When live, the skill group will coordinate between multiple skills to give you the best answer. This is a preview.",
    "Thanks for exploring the Skill Group preview! The production version will intelligently route between skills and provide comprehensive answers.",
  ],
};

export function getMockGreeting(mode: ChatMode): string {
  return MOCK_GREETINGS[mode] ?? "Hello! This is a preview mode.";
}

export function getMockResponse(mode: ChatMode): string {
  const responses = MOCK_RESPONSES[mode];
  if (!responses || responses.length === 0) {
    return "This is a preview response. The full feature is coming soon.";
  }
  return responses[Math.floor(Math.random() * responses.length)];
}
