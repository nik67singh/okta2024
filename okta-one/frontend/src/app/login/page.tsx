/**
 * /login page
 *
 * Renders the LoginForm component. The loginHandler calls our Next.js BFF
 * route GET /api/auth/login, which in turn calls FastAPI to get the Okta
 * authorization URL and redirects the browser there.
 *
 * This is a client component because it needs the onClick handler.
 */
'use client';

import { useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { LoginForm } from '@/components';

interface LoginLocation {
  assign(url: string): void;
}

export function navigateToLogin(location: LoginLocation): void {
  location.assign('/api/auth/login');
}

export default function LoginPage() {
  const searchParams = useSearchParams();
  const error = searchParams.get('error');

  const handleLogin = () => {
    // Redirect browser to our BFF login route, which will redirect to Okta
    navigateToLogin(window.location);
  };

  return (
    <Suspense fallback={null}>
      <LoginForm loginHandler={handleLogin} error={error} />
    </Suspense>
  );
}
