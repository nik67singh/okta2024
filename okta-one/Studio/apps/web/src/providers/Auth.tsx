"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
} from "react";
import {
  useSession,
  signIn as nextAuthSignIn,
  signOut as nextAuthSignOut,
} from "next-auth/react";
import { getSigninConnectUrl } from "@/features/signin/signin-callback-url";

interface Session {
  user: User;
  access_token: string;
  accessToken?: string;
  permissions?: string[];
}

interface User {
  id: string;
  email: string;
  displayName?: string;
  firstName?: string;
  lastName?: string;
  avatarUrl?: string;
  companyName?: string;
  permissions?: string[];
}

interface AuthContextProps {
  session: Session | null;
  user: User | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  permissions: string[];
  signIn: () => Promise<{
    user: User | null;
    session: Session | null;
    error: any;
  }>;
  signOut: () => Promise<{ error: any }>;
}

const AuthContext = createContext<AuthContextProps | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const { data: nextAuthSession, status } = useSession();
  const isLoading = status === "loading";
  const isAuthenticated = status === "authenticated";

  useEffect(() => {
    if (nextAuthSession?.error === "RefreshAccessTokenError") {
      nextAuthSignOut({ callbackUrl: "/signin" });
    }
  }, [nextAuthSession?.error]);

  const permissions: string[] = useMemo(
    () => nextAuthSession?.groups ?? [],
    [nextAuthSession?.groups],
  );

  const { user, session } = useMemo(() => {
    if (!nextAuthSession?.user) {
      return { user: null, session: null };
    }

    const u = nextAuthSession.user;
    const sessionUser = u as typeof u & { companyName?: string };
    const mappedUser: User = {
      id: u.id ?? "",
      email: u.email ?? "",
      displayName: u.name ?? undefined,
      firstName: u.name?.split(" ")[0],
      lastName: u.name?.split(" ").slice(1).join(" ") || undefined,
      avatarUrl: u.image ?? undefined,
      companyName: sessionUser.companyName ?? undefined,
      permissions,
    };

    return {
      user: mappedUser,
      session: {
        user: mappedUser,
        access_token: nextAuthSession.accessToken ?? "",
        accessToken: nextAuthSession.accessToken ?? "",
        permissions,
      },
    };
  }, [nextAuthSession, permissions]);

  const signIn = useCallback(async () => {
    // Every sign-in also runs the Okta One agent login before landing back on
    // the current page, the same as the sign-in page's button.
    const { pathname, search } = window.location;
    await nextAuthSignIn("okta", {
      callbackUrl: getSigninConnectUrl(`${pathname}${search}`),
    });
    return { user: null, session: null, error: null };
  }, []);

  const signOut = useCallback(async () => {
    await nextAuthSignOut({ callbackUrl: "/signin" });
    return { error: null };
  }, []);

  const value: AuthContextProps = useMemo(
    () => ({
      session,
      user,
      isLoading,
      isAuthenticated,
      permissions,
      signIn,
      signOut,
    }),
    [session, user, isLoading, isAuthenticated, permissions, signIn, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuthContext() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuthContext must be used within an AuthProvider");
  }
  return context;
}
