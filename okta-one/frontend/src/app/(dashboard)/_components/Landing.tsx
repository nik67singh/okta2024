'use client';

import { FC, useCallback, useEffect, useRef, useState } from 'react';
import { LandingView } from './LandingView';
import { handleNewThread } from '@/app/actions';
import { useRouter } from 'next/navigation';
import { useThread } from '../_context/ThreadContext';
import { usePendingTitle } from '../_context/PendingTitleContext';
import { useUser } from '../_context/UserContext';
import { FOCUS_COMPOSER_EVENT } from '@/components/UserInput/UserInput';
import { useHolidaySeason } from '@/hooks/useHolidaySeason';

export const Landing: FC = () => {
  const router = useRouter();
  const { addMessage } = useThread();
  const { setPendingTitleThreadId } = usePendingTitle();
  const user = useUser();
  const variant = useHolidaySeason();
  const [submittedPrompt, setSubmittedPrompt] = useState<string | null>(null);
  const submissionTokenRef = useRef<symbol | null>(null);

  useEffect(() => {
    const reset = () => {
      submissionTokenRef.current = null;
      setSubmittedPrompt(null);
    };
    window.addEventListener(FOCUS_COMPOSER_EVENT, reset);
    return () => window.removeEventListener(FOCUS_COMPOSER_EVENT, reset);
  }, []);

  const onSubmitHandler = useCallback(
    async (prompt: string) => {
      const token = Symbol();
      submissionTokenRef.current = token;
      setSubmittedPrompt(prompt);

      const { thread_id } = await handleNewThread(prompt);

      if (submissionTokenRef.current !== token) return;

      setPendingTitleThreadId(thread_id);
      addMessage(thread_id, {
        id: thread_id,
        role: 'human',
        content: prompt,
        timestamp: new Date().toISOString(),
      });
      router.push(`/thread/${thread_id}`);
    },
    [addMessage, setPendingTitleThreadId, router]
  );

  return (
    <LandingView
      userName={user?.name ?? undefined}
      submittedPrompt={submittedPrompt}
      onSubmit={onSubmitHandler}
      variant={variant}
    />
  );
};
