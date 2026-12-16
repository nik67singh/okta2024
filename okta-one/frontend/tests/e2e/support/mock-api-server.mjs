import http from 'node:http';
import { URL } from 'node:url';

const PORT = Number(process.env.MOCK_API_PORT || 8000);

const nowIso = () => new Date().toISOString();
let nextId = 1;
let nextSeq = 1;

function makeId(prefix) {
  return `${prefix}-${nextId++}`;
}

function json(res, status, payload) {
  res.writeHead(status, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify(payload));
}

async function readJson(req) {
  return new Promise((resolve) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => {
      if (chunks.length === 0) {
        resolve({});
        return;
      }
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString('utf8')));
      } catch {
        resolve({});
      }
    });
  });
}

const scenarioForms = {
  laptopApproval: {
    type: 'tool_approval',
    prompt:
      'Before I proceed with your request, I need your approval to create this hardware incident.',
    title: 'Create Hardware Incident',
    summary: 'Filing a hardware ticket for a broken laptop screen.',
    decisions: ['approve', 'reject'],
    form: {
      title: 'Create Hardware Incident',
      description: '**Review required**\n\nDoes the ticket look correct?',
      readonly: true,
      fields: [
        {
          id: 'submitted_summary',
          component_type: 'markdown',
          label: 'Submitted summary',
          value:
            '- **Who is this request for?:** Mock User\n- **Location:** Bengaluru office\n- **Category:** Hardware\n- **How can we assist you?:** Broken laptop screen - requesting a replacement.',
          readonly: true,
        },
      ],
      actions: [
        {
          id: 'cancel',
          label: 'Cancel',
          action: 'reject',
          variant: 'floating',
        },
        {
          id: 'submit',
          label: 'Submit',
          action: 'approve',
          variant: 'primary',
        },
      ],
    },
  },
  deployAskUser: {
    type: 'ask_user',
    prompt: '1. Which environment?\n2. Which region?',
    title: 'A few more details',
    summary: 'Please answer the details below.',
    decisions: [],
    form: {
      title: 'A few more details',
      description:
        '**Please answer the details below**\n\n- Which environment?\n- Which region?',
      readonly: false,
      fields: [
        {
          id: 'q1',
          component_type: 'input_text',
          label: 'Which environment?',
          required: true,
        },
        {
          id: 'q2',
          component_type: 'select',
          label: 'Which region?',
          required: true,
          options: [
            { label: 'US East', value: 'us-east' },
            { label: 'US West', value: 'us-west' },
            { label: 'EU', value: 'eu' },
          ],
        },
      ],
      actions: [
        {
          id: 'cancel',
          label: 'Cancel',
          action: 'cancel',
          variant: 'floating',
        },
        {
          id: 'submit',
          label: 'Continue',
          action: 'submit',
          variant: 'secondary',
        },
      ],
    },
  },
  valueMapping: {
    type: 'ask_user',
    prompt: 'Select a requester and accessories',
    title: 'Value mapping check',
    summary: 'Select a requester and accessories',
    decisions: [],
    form: {
      title: 'Value mapping check',
      description:
        '**Choose the values below**\n\n- Select a requester\n- Select any accessories\n- Submit to continue',
      readonly: false,
      fields: [
        {
          id: 'requested_for',
          component_type: 'lookup',
          label: 'Requested for',
          required: true,
          options: [
            { label: 'Mock User', value: 'mock-user' },
            { label: 'Dana Ing', value: 'dana' },
          ],
        },
        {
          id: 'accessories',
          component_type: 'multi_select',
          label: 'Accessories needed',
          required: true,
          options: [{ label: 'Docking station', value: 'dock' }],
        },
      ],
      actions: [
        {
          id: 'cancel',
          label: 'Cancel',
          action: 'cancel',
          variant: 'floating',
        },
        {
          id: 'submit',
          label: 'Continue',
          action: 'submit',
          variant: 'secondary',
        },
      ],
    },
  },
  equipmentAllFields: {
    type: 'ask_user',
    prompt: 'Equipment request details',
    title: 'Equipment request',
    summary: 'Equipment request details',
    decisions: [],
    form: {
      title: 'Equipment request',
      description:
        '**Complete the request form**\n\nFill out the details below to request new equipment.',
      readonly: false,
      fields: [
        {
          id: 'notice',
          component_type: 'info_banner',
          label: 'Heads up',
          value: 'Standard equipment ships within 3 business days.',
        },
        {
          id: 'requested_for',
          component_type: 'lookup',
          label: 'Requested for',
          required: true,
          options: [
            { label: 'Carol Cline', value: 'carol' },
            { label: 'Dana Ing', value: 'dana' },
            { label: 'Mock User', value: 'mock-user' },
          ],
        },
        {
          id: 'equipment_type',
          component_type: 'select',
          label: 'Equipment type',
          required: true,
          options: [
            { label: 'Laptop', value: 'laptop' },
            { label: 'Monitor', value: 'monitor' },
            { label: 'Headset', value: 'headset' },
          ],
        },
        {
          id: 'business_justification',
          component_type: 'input_text',
          label: 'Business justification',
          required: true,
        },
        {
          id: 'accessories',
          component_type: 'multi_select',
          label: 'Accessories needed',
          options: [
            { label: 'Docking station', value: 'dock' },
            { label: 'Mouse', value: 'mouse' },
            { label: 'Webcam', value: 'webcam' },
          ],
        },
        { id: 'is_urgent', component_type: 'toggle', label: 'Is this urgent?' },
        {
          id: 'confirm_policy',
          component_type: 'checkbox',
          label: 'I confirm this request follows the equipment policy',
          required: true,
        },
        {
          id: 'needed_by',
          component_type: 'date_picker',
          label: 'Needed by',
          required: true,
        },
        {
          id: 'approval_doc',
          component_type: 'file_upload',
          label: 'Attach manager approval (optional)',
        },
        {
          id: 'notes',
          component_type: 'input_textarea',
          label: 'Additional notes',
        },
      ],
      actions: [
        {
          id: 'cancel',
          label: 'Cancel',
          action: 'cancel',
          variant: 'floating',
        },
        {
          id: 'submit',
          label: 'Complete',
          action: 'submit',
          variant: 'secondary',
        },
      ],
    },
  },
};

const seededThreads = [
  {
    thread_id: 'mock-uat-thread-001',
    title: 'What is okta one',
    title_status: 'ready',
    created_at: '2026-07-15T09:31:09.257363+00:00',
    updated_at: '2026-07-15T09:31:09.257363+00:00',
    updatedSeq: nextSeq++,
    messages: [
      {
        id: makeId('msg'),
        role: 'human',
        content: 'What is okta one',
        timestamp: nowIso(),
      },
      {
        id: makeId('msg'),
        role: 'ai',
        content: 'Thanks for connecting! I can help with Okta One workflows.',
        timestamp: nowIso(),
      },
    ],
    pendingInterrupt: null,
  },
  {
    thread_id: 'mock-uat-thread-002',
    title: 'Broken Laptop Screen Ticket',
    title_status: 'ready',
    created_at: '2026-07-15T09:13:28.615509+00:00',
    updated_at: '2026-07-15T09:13:28.615509+00:00',
    updatedSeq: nextSeq++,
    messages: [
      {
        id: makeId('msg'),
        role: 'human',
        content: 'My laptop screen is broken',
        timestamp: nowIso(),
      },
    ],
    pendingInterrupt: {
      ...scenarioForms.laptopApproval,
      form: {
        ...scenarioForms.laptopApproval.form,
        actions: [
          {
            id: 'cancel',
            label: 'Cancel',
            action: 'cancel',
            variant: 'floating',
          },
          {
            id: 'continue',
            label: 'Continue',
            action: 'submit',
            variant: 'secondary',
          },
        ],
      },
    },
  },
  {
    thread_id: 'mock-uat-thread-003',
    title: 'Okta Training Completion Issue',
    title_status: 'ready',
    created_at: '2026-07-14T13:31:15.744447+00:00',
    updated_at: '2026-07-14T13:31:15.744447+00:00',
    updatedSeq: nextSeq++,
    messages: [
      {
        id: makeId('msg'),
        role: 'human',
        content: 'Help with training',
        timestamp: nowIso(),
      },
    ],
    pendingInterrupt: null,
  },
  {
    thread_id: 'mock-editable-hitl-persistence',
    title: 'Editable HITL Persistence',
    title_status: 'ready',
    created_at: '2026-07-13T10:00:00.000000+00:00',
    updated_at: '2026-07-13T10:00:00.000000+00:00',
    updatedSeq: nextSeq++,
    messages: [],
    pendingInterrupt: scenarioForms.deployAskUser,
  },
  {
    thread_id: 'mock-thread-1',
    title: 'New conversation',
    title_status: 'ready',
    created_at: nowIso(),
    updated_at: nowIso(),
    updatedSeq: nextSeq++,
    messages: [],
    pendingInterrupt: null,
  },
];

const threads = new Map(seededThreads.map((t) => [t.thread_id, t]));

function touch(thread) {
  thread.updated_at = nowIso();
  thread.updatedSeq = nextSeq++;
}

function findScenarioForMessage(message) {
  const lower = String(message || '').toLowerCase();
  if (lower.includes('mock sse error')) return { type: 'sse-error' };
  if (lower.includes('mock upstream error')) return { type: 'upstream-error' };
  if (lower.includes('mock upstream throw')) return { type: 'upstream-throw' };
  if (
    lower.includes('laptop') ||
    lower.includes('broken screen') ||
    lower.includes('hardware')
  ) {
    return { type: 'interrupt', interrupt: scenarioForms.laptopApproval };
  }
  if (
    lower.includes('deploy') ||
    lower.includes('environment') ||
    lower.includes('region')
  ) {
    return { type: 'interrupt', interrupt: scenarioForms.deployAskUser };
  }
  if (
    lower.includes('value mapping') ||
    lower.includes('lookup mapping') ||
    lower.includes('multiselect mapping')
  ) {
    return { type: 'interrupt', interrupt: scenarioForms.valueMapping };
  }
  if (
    lower.includes('equipment') ||
    lower.includes('new hire') ||
    lower.includes('onboarding')
  ) {
    return { type: 'interrupt', interrupt: scenarioForms.equipmentAllFields };
  }
  return { type: 'fallback' };
}

function summaryFromFormValues(formValues) {
  const entries = Object.entries(formValues || {});
  if (entries.length === 0) return 'cancel';
  return entries.map(([k, v]) => `- **${k}:** ${v}`).join('\n');
}

function followUpOptionsText() {
  return [
    '\n\nHere are some things you can ask me next:',
    '- What is Okta One?',
    '- My laptop screen is broken',
    '- I need to deploy to a new environment',
    '- I need to request equipment for a new hire',
  ].join('\n');
}

function writeSseThinking(res, labels) {
  res.writeHead(200, {
    'Content-Type': 'text/event-stream',
    'Cache-Control': 'no-cache, no-transform',
    Connection: 'keep-alive',
    'X-Accel-Buffering': 'no',
  });

  let i = 0;
  const tick = () => {
    if (i >= labels.length) {
      res.end();
      return;
    }
    const label = labels[i++];
    const payload = JSON.stringify({
      ui: [
        { name: 'thinking', props: { steps: [{ node: 'mock', text: label }] } },
      ],
    });
    res.write(`event: values\ndata: ${payload}\n\n`);
    setTimeout(tick, 15);
  };

  tick();
}

const server = http.createServer(async (req, res) => {
  const method = req.method || 'GET';
  const parsed = new URL(req.url || '/', `http://127.0.0.1:${PORT}`);
  const path = parsed.pathname;

  if (path === '/health') {
    json(res, 200, { ok: true });
    return;
  }

  if (path === '/api/v1/auth/me' && method === 'GET') {
    json(res, 200, {
      authenticated: true,
      user: {
        sub: 'mock-user-00u1',
        email: 'mock.user@okta.example',
        name: 'Mock User',
        department: 'Engineering',
        location: 'Bengaluru office',
        worker_type: 'employee',
      },
      connectors: {
        google: { connected: false },
        jira: { connected: false },
        servicenow: { connected: false },
        workday: { connected: false },
      },
      token_ref_id: 'mock-ref-id',
      interaction_uris: {
        servicenow: 'https://mock.example/connect/servicenow',
        workday: 'https://mock.example/connect/workday',
      },
    });
    return;
  }

  if (path === '/api/v1/langgraph/threads' && method === 'GET') {
    const limit = Math.min(
      Number(parsed.searchParams.get('limit') || '20'),
      100
    );
    const offset = Math.max(
      Number(parsed.searchParams.get('offset') || '0'),
      0
    );
    const list = [...threads.values()]
      .sort((a, b) => b.updatedSeq - a.updatedSeq)
      .slice(offset, offset + limit)
      .map(({ thread_id, title, title_status, created_at, updated_at }) => ({
        thread_id,
        title,
        title_status,
        created_at,
        updated_at,
      }));
    json(res, 200, { threads: list });
    return;
  }

  if (path === '/api/v1/langgraph/threads' && method === 'POST') {
    const body = await readJson(req);
    const prompt = String(body?.prompt || body?.title || '').trim();
    const id = makeId('mock-thread');
    const title = prompt
      ? prompt.split(/\s+/).slice(0, 6).join(' ')
      : 'New conversation';
    const thread = {
      thread_id: id,
      title: title || 'New conversation',
      title_status: 'ready',
      created_at: nowIso(),
      updated_at: nowIso(),
      updatedSeq: nextSeq++,
      messages: [],
      pendingInterrupt: null,
    };
    threads.set(id, thread);
    json(res, 201, { thread_id: id, ...thread });
    return;
  }

  const metaMatch = path.match(/^\/api\/v1\/langgraph\/threads\/([^/]+)$/);
  if (metaMatch && method === 'GET') {
    const id = decodeURIComponent(metaMatch[1]);
    if (id === 'mock-history-error') {
      json(res, 200, { title: 'Mock history error' });
      return;
    }
    const thread = threads.get(id);
    if (!thread) {
      json(res, 404, { detail: 'not found' });
      return;
    }
    json(res, 200, { title: thread.title });
    return;
  }

  if (metaMatch && method === 'DELETE') {
    const id = decodeURIComponent(metaMatch[1]);
    threads.delete(id);
    json(res, 200, { ok: true });
    return;
  }

  const historyMatch = path.match(
    /^\/api\/v1\/langgraph\/threads\/([^/]+)\/history$/
  );
  if (historyMatch && method === 'GET') {
    const id = decodeURIComponent(historyMatch[1]);
    if (id === 'mock-history-error') {
      json(res, 500, { detail: 'mock history load failed' });
      return;
    }
    const thread = threads.get(id);
    if (!thread) {
      json(res, 404, { detail: 'not found' });
      return;
    }
    json(res, 200, { messages: thread.messages });
    return;
  }

  const interruptMatch = path.match(
    /^\/api\/v2\/langgraph\/threads\/([^/]+)\/interrupt$/
  );
  if (interruptMatch && method === 'GET') {
    const id = decodeURIComponent(interruptMatch[1]);
    const thread = threads.get(id);
    if (!thread) {
      json(res, 404, { detail: 'not found' });
      return;
    }
    json(res, 200, thread.pendingInterrupt ?? null);
    return;
  }

  const feedbackMatch = path.match(
    /^\/api\/v1\/langgraph\/threads\/([^/]+)\/feedback$/
  );
  if (feedbackMatch && method === 'POST') {
    json(res, 200, { ok: true });
    return;
  }

  const streamMatch = path.match(
    /^\/api\/v2\/langgraph\/threads\/([^/]+)\/runs\/stream$/
  );
  if (streamMatch && method === 'POST') {
    const id = decodeURIComponent(streamMatch[1]);
    const thread = threads.get(id);
    if (!thread) {
      json(res, 404, { detail: 'not found' });
      return;
    }

    const body = await readJson(req);
    const message = String(body?.message || '');
    const formValues = body?.form_values || undefined;

    const scenario = findScenarioForMessage(message);
    if (scenario.type === 'sse-error') {
      res.writeHead(200, {
        'Content-Type': 'text/event-stream',
        'Cache-Control': 'no-cache, no-transform',
        Connection: 'keep-alive',
      });
      res.write(
        `event: error\ndata: ${JSON.stringify({ error: 'MockSseError', message: 'Mock streamed error from agent' })}\n\n`
      );
      res.end();
      return;
    }
    if (scenario.type === 'upstream-error') {
      json(res, 503, { detail: 'Mock upstream failure from agent service' });
      return;
    }
    if (scenario.type === 'upstream-throw') {
      req.socket.destroy();
      return;
    }

    if (thread.pendingInterrupt) {
      const pending = thread.pendingInterrupt;
      const displayText = formValues
        ? summaryFromFormValues(formValues)
        : message || 'cancel';
      const normalizedDecision = String(message || '')
        .trim()
        .toLowerCase();
      thread.messages.push({
        id: makeId('msg'),
        role: 'human',
        content: displayText,
        timestamp: nowIso(),
      });
      thread.pendingInterrupt = null;
      let aiContent = `Thanks — using "${displayText}", I will continue.`;
      if (pending.type === 'tool_approval') {
        aiContent = 'Thanks for connecting!';
      }
      if (displayText === 'cancel') {
        aiContent = 'Thanks for connecting!';
      }
      if (pending.type === 'tool_approval' && normalizedDecision === 'reject') {
        aiContent = 'Thanks for connecting!';
      }
      if (
        pending.type === 'tool_approval' &&
        normalizedDecision === 'approve'
      ) {
        aiContent = 'Thanks for connecting!';
      }
      aiContent += followUpOptionsText();
      thread.messages.push({
        id: makeId('msg'),
        role: 'ai',
        content: aiContent,
        timestamp: nowIso(),
        thinking_steps: [
          { node: 'mock', text: 'Reading the submitted details' },
          { node: 'mock', text: 'Checking the form values' },
          { node: 'mock', text: 'Preparing the follow-up' },
        ],
      });
      touch(thread);
      writeSseThinking(res, [
        'Reading the submitted details',
        'Checking the form values',
        'Preparing the follow-up',
      ]);
      return;
    }

    thread.messages.push({
      id: makeId('msg'),
      role: 'human',
      content: message,
      timestamp: nowIso(),
    });

    if (scenario.type === 'interrupt') {
      thread.pendingInterrupt = JSON.parse(JSON.stringify(scenario.interrupt));
      touch(thread);
      const labels =
        thread.pendingInterrupt.type === 'tool_approval'
          ? [
              'Reviewing your request',
              'Preparing action details',
              'Waiting for your approval',
            ]
          : [
              'Reviewing your request',
              'Checking what details are missing',
              'Preparing the form',
            ];
      writeSseThinking(res, labels);
      return;
    }

    thread.messages.push({
      id: makeId('msg'),
      role: 'ai',
      content:
        "Thanks for connecting! I'm here to help. What would you like to do today?" +
        followUpOptionsText(),
      timestamp: nowIso(),
      thinking_steps: [
        { node: 'mock', text: 'Reading your message' },
        { node: 'mock', text: 'Checking available mock scenarios' },
        { node: 'mock', text: 'Drafting a response' },
      ],
    });
    touch(thread);
    writeSseThinking(res, [
      'Reading your message',
      'Checking available mock scenarios',
      'Drafting a response',
    ]);
    return;
  }

  json(res, 404, { detail: `Unmocked endpoint: ${method} ${path}` });
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`[mock-api] listening on http://127.0.0.1:${PORT}`);
});
