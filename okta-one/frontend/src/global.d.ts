interface MeResponse {
  authenticated: boolean;
  user: {
    sub: string;
    email: string;
    name?: string;
    country?: string;
    state?: string;
    department?: string;
    direct_report?: boolean;
    location?: string;
    manager?: string;
    worker_type?: string;
  } | null;
  connectors: Record<Connector, { connected: boolean; error?: string }>;
  token_ref_id: string | null;
  interaction_uris: Record<string, string>;
}

type PromptHandler = (prompt: string, form: HTMLFormElement) => void;

type TitleStatus = 'ready' | 'pending' | 'failed';

interface RecentChat {
  id: string;
  label: string;
  status?: TitleStatus;
  createdAt?: string;
}

interface RecentsResponse {
  recents: RecentChat[];
  hasMore: boolean;
}

/**
 * Data classification: Okta Restricted — Okta Data Classification and Handling
 * Standard. A thread's messages carry conversation content that can include
 * personal information, so Thread/Message are Restricted.
 */
interface Thread {
  id: string;
  title: string;
  messages: Message[];
}

type Role = 'human' | 'ai' | 'error';

interface ThinkingStep {
  node: string;
  text: string;
}

interface Source {
  uri: string;
  title: string;
}

/**
 * A generic, extensible HITL form field. `component_type` is intentionally a
 * bare `string` (not a union) — the renderer falls back to `input_text` for
 * any value it doesn't recognize, so the backend can add new component types
 * without a client release. See HitlFormField.KNOWN_COMPONENT_TYPES for the
 * set with a dedicated renderer today.
 */
interface HitlFormFieldOption {
  label: string;
  value: string;
}

interface HitlFormField {
  id: string;
  component_type: string;
  label: string;
  value?: string | string[] | boolean | null;
  required?: boolean;
  readonly?: boolean;
  options?: HitlFormFieldOption[];
  placeholder?: string | null;
}

interface HitlFormAction {
  id?: string;
  label: string;
  action?: 'approve' | 'reject' | 'cancel' | 'submit' | string;
  value?: string;
  field_id?: string;
  form_values?: Record<string, string>;
  variant?: 'primary' | 'secondary' | 'tertiary' | 'floating';
}

/**
 * The structured HITL form contract. The renderer treats `fields` and
 * `actions` as the source of truth for editability and available buttons.
 */
interface HitlForm {
  title: string;
  caption?: string | null;
  description?: string | null;
  readonly?: boolean;
  fields: HitlFormField[];
  actions?: HitlFormAction[];
  form_actions?: HitlFormAction[];
}

interface HitlApproval {
  type: string;
  title: string;
  summary: string;
  decisions: string[];
  /** Source of truth for rendering HITL form UI. */
  form?: HitlForm | null;
}

/**
 * Data classification: Okta Restricted — Okta Data Classification and Handling
 * Standard. Feedback comments are free text tied to conversation content, so
 * they are classified consistently with the conversation itself (Restricted).
 */
interface MessageFeedback {
  helpful: boolean;
  reasons?: string[] | null;
  comment?: string | null;
}

/**
 * Data classification: Okta Restricted — Okta Data Classification and Handling
 * Standard. Message content is conversation text that can include personal
 * information.
 */
interface Message {
  id: string;
  role: Role;
  content: string;
  timestamp: string;
  thinking_steps?: ThinkingStep[] | null;
  source_list?: Source[] | null;
  hitl?: HitlApproval;
  feedback?: MessageFeedback | null;
  /**
   * Set when this AI message is a resolved HITL control prompt (an approval
   * ask, an ask_user question, a clarifying question) rather than an assistant
   * answer. The agent persists these so the model remembers the exchange on
   * later turns; we suppress answer-only affordances (feedback, copy) on them.
   */
  hitl_kind?: string | null;
}

/**
 * Data classification: Okta Restricted — Okta Data Classification and Handling
 * Standard. Ticket short_description/description can carry employee personal
 * information (HR/IT/T&E cases), matching the backend connector's tier.
 */
interface ServiceNowTicket {
  id: string;
  number: string;
  short_description: string;
  description: string;
  status: string;
  created_at: string;
  url: string;
  domain: string;
}

interface ServiceNowTicketsResponse {
  tickets: ServiceNowTicket[];
}

type HalloweenDexCostume = 'witch' | 'ghost' | 'pumpkin';

type Connector = 'google' | 'jira' | 'servicenow' | 'workday';
type ConnectorMap = MeResponse['connectors'];

interface SpeechRecognitionEvent extends Event {
  readonly resultIndex: number;
  readonly results: SpeechRecognitionResultList;
}

interface SpeechRecognition extends EventTarget {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEvent) => void) | null;
  onerror: ((event: Event) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

interface Window {
  SpeechRecognition: new () => SpeechRecognition;
  webkitSpeechRecognition: new () => SpeechRecognition;
}

interface HTMLElement {
  showPopover(): void;
  hidePopover(): void;
}
