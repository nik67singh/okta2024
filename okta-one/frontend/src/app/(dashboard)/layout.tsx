import { ReactNode } from 'react';
import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';
import { ApiError, getMe } from '@/lib/apiClient';
import { DashboardLayout } from './_components/DashboardLayout';
import { handleLogout } from '@/app/actions';

export default async function Layout({ children }: { children: ReactNode }) {
  const cookieHeader = (await cookies()).toString();
  let me: MeResponse | null = null;

  try {
    me = await getMe(cookieHeader);
    if (!me.authenticated || !me.user) redirect('/login');
  } catch (err) {
    if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
      redirect('/api/auth/logout');
    }
    throw err;
  }

  return (
    <DashboardLayout
      user={me.user}
      connectors={me.connectors ?? {}}
      interactionUris={me.interaction_uris ?? {}}
      logoutHandler={handleLogout}
    >
      {children}
    </DashboardLayout>
  );
}
