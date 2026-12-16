import { fireEvent, render, screen } from '@testing-library/react';
import { Conversation } from './Conversation';
import { DEFAULT_THINKING_FALLBACK_TEXT } from './constants';
import { MOCK_THREAD, MOCK_THREAD_WITH_ERROR } from './data.mock';

const mockOnFeedbackSubmit = jest.fn().mockResolvedValue(undefined);

// Add this helper
const isNonInteractive = (el: HTMLElement) =>
  el.hasAttribute('disabled') || el.getAttribute('aria-disabled') === 'true';

const approvalForm = (title: string, summary: string): HitlForm => ({
  title,
  description: summary,
  fields: [
    {
      id: 'summary',
      component_type: 'input_textarea',
      label: 'Summary',
      value: summary,
      readonly: true,
    },
  ],
  actions: [
    { id: 'cancel', label: 'Cancel', action: 'cancel' },
    { id: 'submit', label: 'Submit', action: 'submit', variant: 'primary' },
  ],
});

const editableForm = (title: string, summary: string): HitlForm => ({
  title,
  description: summary,
  fields: [
    {
      id: 'location',
      component_type: 'input_text',
      label: 'Location',
      value: 'Bengaluru office',
      required: true,
    },
  ],
  actions: [
    { id: 'cancel', label: 'Cancel', action: 'cancel' },
    { id: 'submit', label: 'Submit', action: 'submit', variant: 'primary' },
  ],
});

describe('Conversation', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(
      <Conversation
        thread={MOCK_THREAD}
        onFeedbackSubmit={mockOnFeedbackSubmit}
      />
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('should match snapshot with thinking', () => {
    const { asFragment } = render(
      <Conversation
        thread={MOCK_THREAD}
        isThinking={true}
        onFeedbackSubmit={mockOnFeedbackSubmit}
      />
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('should match snapshot with error', () => {
    const { asFragment } = render(
      <Conversation
        thread={MOCK_THREAD_WITH_ERROR}
        onFeedbackSubmit={mockOnFeedbackSubmit}
      />
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('shows only the latest review HITL card after refreshed history loads', () => {
    const thread: Thread = {
      id: 'multi-hitl-thread',
      title: 'Multiple HITL cards',
      messages: [
        {
          id: 'user-1',
          role: 'human',
          content: 'Please create several tickets one by one.',
          timestamp: '2026-06-22T09:00:00Z',
        },
        {
          id: 'hitl-1',
          role: 'ai',
          content: 'Submit VPN ticket.',
          timestamp: '2026-06-22T09:01:00Z',
          hitl: {
            type: 'tool_approval',
            title: 'Create VPN support ticket',
            summary: 'Open a support ticket for a VPN certificate issue.',
            decisions: ['submit', 'cancel'],
            form: approvalForm(
              'Create VPN support ticket',
              'Open a support ticket for a VPN certificate issue.'
            ),
          },
        },
        {
          id: 'decision-1',
          role: 'human',
          content: 'Submitted',
          timestamp: '2026-06-22T09:02:00Z',
        },
        {
          id: 'hitl-2',
          role: 'ai',
          content: 'Submit charger ticket.',
          timestamp: '2026-06-22T09:03:00Z',
          hitl: {
            type: 'tool_approval',
            title: 'Create charger replacement ticket',
            summary: 'Open a hardware ticket for a replacement USB-C charger.',
            decisions: ['submit', 'cancel'],
            form: approvalForm(
              'Create charger replacement ticket',
              'Open a hardware ticket for a replacement USB-C charger.'
            ),
          },
        },
        {
          id: 'decision-2',
          role: 'human',
          content: 'Submitted',
          timestamp: '2026-06-22T09:04:00Z',
        },
        {
          id: 'hitl-3',
          role: 'ai',
          content: 'Submit access request.',
          timestamp: '2026-06-22T09:05:00Z',
          hitl: {
            type: 'tool_approval',
            title: 'Create access request ticket',
            summary: 'Open an access request ticket for a missing application.',
            decisions: ['submit', 'cancel'],
            form: approvalForm(
              'Create access request ticket',
              'Open an access request ticket for a missing application.'
            ),
          },
        },
      ],
    };

    render(
      <Conversation thread={thread} onFeedbackSubmit={mockOnFeedbackSubmit} />
    );

    expect(screen.getByText('Submit VPN ticket.')).toBeVisible();
    expect(screen.getByText('Submit charger ticket.')).toBeVisible();
    expect(screen.getByText('Create access request ticket')).toBeVisible();

    const submitButtons = screen.getAllByRole('button', { name: 'Submit' });
    const cancelButtons = screen.getAllByRole('button', { name: 'Cancel' });
    expect(submitButtons).toHaveLength(1);
    expect(cancelButtons).toHaveLength(1);
    expect(isNonInteractive(submitButtons[0])).toBe(false);
    expect(isNonInteractive(cancelButtons[0])).toBe(false);
  });

  it('keeps actions visible for each sequential live HITL card', () => {
    const onHitlDecision = jest.fn();
    const actions = [
      {
        id: 'hitl-1',
        title: 'Create VPN support ticket',
        summary: 'Open a support ticket for a VPN certificate issue.',
        click: 'submit' as const,
        decision: 'submit',
      },
      {
        id: 'hitl-2',
        title: 'Create charger replacement ticket',
        summary: 'Open a hardware ticket for a replacement USB-C charger.',
        click: 'cancel' as const,
        decision: 'Wrong charger model',
      },
      {
        id: 'hitl-3',
        title: 'Create laptop repair ticket',
        summary: 'Open a hardware ticket for a laptop screen repair.',
        click: 'submit' as const,
        decision: 'submit',
      },
      {
        id: 'hitl-4',
        title: 'Create access request ticket',
        summary: 'Open an access request ticket for a missing application.',
        click: 'cancel' as const,
        decision: 'Wrong access level',
      },
    ];

    // Next creates a fresh HITL message id for each live action, and the card
    // receives `${message.id}-action-popup` as its action identity.
    const makeThread = (action: (typeof actions)[number]): Thread => ({
      id: 'sequential-hitl-thread',
      title: 'Sequential HITL cards',
      messages: [
        {
          id: 'user-1',
          role: 'human',
          content: 'Please create several tickets one by one.',
          timestamp: '2026-06-22T09:00:00Z',
        },
        {
          id: action.id,
          role: 'ai',
          content: action.summary,
          timestamp: '2026-06-22T09:01:00Z',
          hitl: {
            type: 'tool_approval',
            title: action.title,
            summary: action.summary,
            decisions: ['submit', 'cancel'],
            form: approvalForm(action.title, action.summary),
          },
        },
      ],
    });

    const { rerender } = render(
      <Conversation
        thread={makeThread(actions[0])}
        onHitlDecision={onHitlDecision}
        onFeedbackSubmit={mockOnFeedbackSubmit}
      />
    );

    actions.forEach((action, index) => {
      rerender(
        <Conversation
          thread={makeThread(action)}
          onHitlDecision={onHitlDecision}
          onFeedbackSubmit={mockOnFeedbackSubmit}
        />
      );

      expect(screen.getByText(action.title)).toBeVisible();
      expect(screen.getAllByText(action.summary).length).toBeGreaterThan(0);
      expect(screen.getByRole('button', { name: 'Submit' })).toBeVisible();
      expect(screen.getByRole('button', { name: 'Cancel' })).toBeVisible();

      if (action.click === 'submit') {
        fireEvent.click(screen.getByRole('button', { name: 'Submit' }));
      } else {
        fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
      }

      // The submitted action disables its own buttons, then the next rerender
      // must show fresh enabled buttons for the next HITL action.
      expect(
        isNonInteractive(screen.getByRole('button', { name: 'Submit' }))
      ).toBe(true);
      expect(
        isNonInteractive(screen.getByRole('button', { name: 'Cancel' }))
      ).toBe(true);
      expect(onHitlDecision).toHaveBeenCalledTimes(index + 1);
      expect(onHitlDecision).toHaveBeenLastCalledWith(
        action.click,
        action.click === 'submit' ? 'Submit' : 'Cancel'
      );
    });
  });

  it('renders legacy HITL approvals without a backend form as a readonly form', () => {
    const onHitlDecision = jest.fn();
    const legacyContent = [
      'Please review and submit this action:',
      '',
      '- Action: Raise hardware support request',
      '- Employee: Uthaiah BB',
      '- Issue: Laptop blank screen',
      '- Location: Bengaluru (Office)',
      '- Department: BT Engineering Services',
      '',
      'Reply **submit** to continue or **cancel** to stop.',
    ].join('\n');
    const thread: Thread = {
      id: 'legacy-hitl-thread',
      title: 'Blank Laptop Screen Issue',
      messages: [
        {
          id: 'user-1',
          role: 'human',
          content: 'my laptop has blank screen can u raise a IT req ?',
          timestamp: '2026-07-15T08:59:04Z',
        },
        {
          id: 'hitl-log-0',
          role: 'ai',
          content: legacyContent,
          timestamp: '2026-07-15T08:59:04Z',
          hitl: {
            type: 'tool_approval',
            title: 'Raise hardware support request',
            summary:
              'Raise an IT support request for Uthaiah BB regarding a blank screen issue on their laptop in Bengaluru office.',
            decisions: ['submit', 'cancel'],
          },
        },
      ],
    };

    render(
      <Conversation
        thread={thread}
        onHitlDecision={onHitlDecision}
        onFeedbackSubmit={mockOnFeedbackSubmit}
      />
    );

    expect(
      screen.getAllByText('Raise hardware support request').length
    ).toBeGreaterThan(0);
    expect(screen.getByText('Employee')).toBeVisible();
    expect(screen.getByText('Uthaiah BB')).toBeVisible();
    expect(
      screen.queryByText(/Reply submit to continue/i)
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /submit/i }));
    expect(onHitlDecision).toHaveBeenCalledWith('submit', 'submit');
  });

  it('hides legacy HITL review actions when it is not latest', () => {
    const legacyContent = [
      'Please review and submit this action:',
      '',
      '- Action: Raise hardware support request',
      '- Employee: Uthaiah BB',
    ].join('\n');
    const thread: Thread = {
      id: 'legacy-hitl-history-thread',
      title: 'Blank Laptop Screen Issue',
      messages: [
        {
          id: 'user-1',
          role: 'human',
          content: 'my laptop has blank screen can u raise a IT req ?',
          timestamp: '2026-07-15T08:59:04Z',
        },
        {
          id: 'hitl-log-0',
          role: 'ai',
          content: legacyContent,
          timestamp: '2026-07-15T08:59:04Z',
          hitl: {
            type: 'tool_approval',
            title: 'Raise hardware support request',
            summary:
              'Raise an IT support request for Uthaiah BB regarding a blank screen issue.',
            decisions: ['submit', 'cancel'],
          },
        },
        {
          id: 'hitl-log-1',
          role: 'human',
          content: 'Approved',
          timestamp: '2026-07-15T08:59:04Z',
        },
      ],
    };

    render(
      <Conversation thread={thread} onFeedbackSubmit={mockOnFeedbackSubmit} />
    );

    expect(screen.getByText(/Raise hardware support request/)).toBeVisible();
    expect(screen.getByText(/Uthaiah BB/)).toBeVisible();
    expect(
      screen.queryByRole('button', { name: 'Submit' })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Cancel' })
    ).not.toBeInTheDocument();
  });

  it('keeps submitted editable HITL overview visible while hiding the form', () => {
    const thread: Thread = {
      id: 'submitted-editable-hitl-thread',
      title: 'Submitted editable HITL',
      messages: [
        {
          id: 'user-1',
          role: 'human',
          content: 'Create a hardware ticket.',
          timestamp: '2026-06-22T09:00:00Z',
        },
        {
          id: 'hitl-1',
          role: 'ai',
          content: 'Please review and submit.',
          timestamp: '2026-06-22T09:01:00Z',
          hitl: {
            type: 'ask_user',
            title: 'Create Hardware Incident',
            summary: '',
            decisions: [],
            form: editableForm(
              'Create Hardware Incident',
              'Please review and edit as needed.'
            ),
          },
        },
        {
          id: 'submitted-summary',
          role: 'human',
          content: 'Backend custom form summary',
          timestamp: '2026-06-22T09:02:00Z',
        },
      ],
    };

    render(
      <Conversation thread={thread} onFeedbackSubmit={mockOnFeedbackSubmit} />
    );

    expect(screen.getByText('Backend custom form summary')).toBeVisible();
    expect(screen.getByText('Please review and submit.')).toBeVisible();
    expect(
      screen.queryByRole('heading', { name: 'Create Hardware Incident' })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Submit' })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Cancel' })
    ).not.toBeInTheDocument();
  });

  it('does not show feedback or copy controls for form-only HITL messages', () => {
    const thread: Thread = {
      id: 'form-only-thread',
      title: 'Form only',
      messages: [
        {
          id: 'user-1',
          role: 'human',
          content: 'Create a bonus ticket.',
          timestamp: '2026-06-22T09:00:00Z',
        },
        {
          id: 'hitl-1',
          role: 'ai',
          content: '',
          timestamp: '2026-06-22T09:01:00Z',
          thinking_steps: [
            { node: 'hitl', text: 'Reviewing your request' },
            { node: 'hitl', text: 'Preparing the form' },
          ],
          hitl: {
            type: 'ask_user',
            title: 'Annual corporate bonus',
            summary: '',
            decisions: [],
            form: approvalForm('Annual corporate bonus', 'Review details.'),
          },
        },
      ],
    };

    render(
      <Conversation thread={thread} onFeedbackSubmit={mockOnFeedbackSubmit} />
    );

    expect(
      screen.queryByRole('button', { name: 'Copy response' })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Thumbs up' })
    ).not.toBeInTheDocument();
    expect(screen.getAllByText('Review details.').length).toBeGreaterThan(0);
  });

  it('shows thinking steps for HITL forms', () => {
    const thread: Thread = {
      id: 'hitl-thinking-thread',
      title: 'HITL thinking',
      messages: [
        {
          id: 'user-1',
          role: 'human',
          content: 'Create a bonus ticket.',
          timestamp: '2026-06-22T09:00:00Z',
        },
        {
          id: 'hitl-1',
          role: 'ai',
          content: '',
          timestamp: '2026-06-22T09:01:00Z',
          thinking_steps: [
            { node: 'hitl', text: 'Reviewing your request' },
            { node: 'hitl', text: 'Preparing the form' },
          ],
          hitl: {
            type: 'ask_user',
            title: 'Annual corporate bonus',
            summary: '',
            decisions: [],
            form: approvalForm('Annual corporate bonus', 'Review details.'),
          },
        },
      ],
    };

    render(
      <Conversation thread={thread} onFeedbackSubmit={mockOnFeedbackSubmit} />
    );

    fireEvent.click(screen.getByRole('button', { name: 'Thinking' }));
    expect(screen.getByText('Reviewing your request')).toBeVisible();
    expect(screen.getByText('Preparing the form')).toBeVisible();
  });

  it('shows generic fallback thinking text when HITL thinking_steps are missing', () => {
    const thread: Thread = {
      id: 'hitl-fallback-thinking-thread',
      title: 'HITL fallback thinking',
      messages: [
        {
          id: 'user-1',
          role: 'human',
          content: 'Create a bonus ticket.',
          timestamp: '2026-06-22T09:00:00Z',
        },
        {
          id: 'hitl-1',
          role: 'ai',
          content: '',
          timestamp: '2026-06-22T09:01:00Z',
          hitl: {
            type: 'ask_user',
            title: 'Annual corporate bonus',
            summary: '',
            decisions: [],
            form: approvalForm('Annual corporate bonus', ''),
          },
        },
      ],
    };

    render(
      <Conversation thread={thread} onFeedbackSubmit={mockOnFeedbackSubmit} />
    );

    fireEvent.click(screen.getByRole('button', { name: 'Thinking' }));
    expect(screen.getByText(DEFAULT_THINKING_FALLBACK_TEXT)).toBeVisible();
  });

  it('hides prompt text for recognized HITL forms without feedback or copy controls', () => {
    const prompt =
      'Sure, I created a ticket for you. Please review and submit.';
    const thread: Thread = {
      id: 'prompt-form-thread',
      title: 'Prompt plus form',
      messages: [
        {
          id: 'user-1',
          role: 'human',
          content: 'Create a bonus ticket.',
          timestamp: '2026-06-22T09:00:00Z',
        },
        {
          id: 'hitl-1',
          role: 'ai',
          content: prompt,
          timestamp: '2026-06-22T09:01:00Z',
          hitl: {
            type: 'ask_user',
            title: 'Annual corporate bonus',
            summary: prompt,
            decisions: [],
            form: approvalForm('Annual corporate bonus', 'Review details.'),
          },
        },
      ],
    };

    render(
      <Conversation thread={thread} onFeedbackSubmit={mockOnFeedbackSubmit} />
    );

    expect(screen.queryByText(prompt)).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Copy response' })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Thumbs up' })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Thumbs down' })
    ).not.toBeInTheDocument();
  });
});
