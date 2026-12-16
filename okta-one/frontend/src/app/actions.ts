'use server';

import { cookies } from 'next/headers';
import {
  deleteThread as deleteThreadClient,
  getAIResponse,
  getThreadInterrupt,
  getThreadMessageHistory,
  getThreadMetadata,
  postLogout,
  postNewThread,
} from '@/lib/apiClient';
import { normalizeHitlForm } from '@/lib/hitlForm';
import { redirect } from 'next/navigation';

export async function handleLogout() {
  const cookieStore = await cookies();
  // Revoke server-side state (Redis session). The api's response carries
  // its own Set-Cookie clear headers but those land on the internal
  // server-to-server fetch, not on the browser-bound response — they don't
  // propagate. Cookie-clearing for the browser is handled by the redirect
  // target below.
  await postLogout(cookieStore.toString()).catch(() => {});

  // Cannot use ``cookieStore.delete`` here to clear both cookie shapes:
  // ``cookies().delete()`` (and ``set()``) dedupe by cookie name, so calling
  // them twice with different Domain attributes silently keeps only the
  // last call. Routing through ``/api/auth/logout`` (GET) lets us emit two
  // Set-Cookie headers via ``res.headers.append('set-cookie', ...)`` —
  // host-only and domain-scoped — both of which the browser needs to clear
  // legacy + new cookie shapes after the COOKIE_DOMAIN migration. Without
  // this, a leftover cookie causes a frontend /login ↔ /logout redirect
  // loop. See frontend/src/app/api/auth/logout/route.ts and
  // api/src/app/services/session.py.
  redirect('/api/auth/logout');
}

export async function handleNewThread(
  prompt: string
): Promise<{ thread_id: string }> {
  const cookieStore = await cookies();
  const { thread_id } = await postNewThread(cookieStore.toString(), prompt);
  return { thread_id };
}

export async function getThread(id: string): Promise<Thread> {
  const cookieStore = await cookies();
  const cookie = cookieStore.toString();
  const { title } = await getThreadMetadata(cookie, id);
  const { messages } = await getThreadMessageHistory(cookie, id);
  // A transient failure on the interrupt lookup must not break the whole
  // thread load — treat it like "not paused" and let the user keep reading.
  const interrupt = await getThreadInterrupt(cookie, id).catch(() => null);
  if (interrupt) {
    messages.push({
      id: `hitl-${id}-${crypto.randomUUID()}`,
      role: 'ai',
      content: interrupt.prompt,
      timestamp: new Date().toISOString(),
      ...(interrupt.form && {
        hitl: {
          type: interrupt.type,
          title: interrupt.title ?? '',
          summary: interrupt.summary ?? '',
          decisions: interrupt.decisions,
          form: normalizeHitlForm(interrupt.form),
        },
      }),
    });
  }
  return { id, title, messages };
}

export async function deleteThread(threadId: string): Promise<void> {
  const cookieStore = await cookies();
  await deleteThreadClient(cookieStore.toString(), threadId);
}

export async function handlePrompt(
  id: string,
  message: string
): Promise<unknown> {
  const cookieStore = await cookies();
  const response = await getAIResponse(cookieStore.toString(), id, message);
  return response;
}
