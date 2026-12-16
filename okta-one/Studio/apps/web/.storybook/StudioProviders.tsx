import { useEffect, useState, type ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SessionProvider } from "next-auth/react";
import { AuthProvider } from "../src/providers/Auth";
import { CapabilityProvider } from "../src/providers/Capability";
import { session } from "./fixtures";

export function StudioProviders({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { retry: false, refetchOnWindowFocus: false },
          mutations: { retry: false },
        },
      }),
  );
  useEffect(
    () => () => {
      void client.cancelQueries();
      client.clear();
    },
    [client],
  );
  return (
    <SessionProvider
      session={session}
      refetchInterval={0}
      refetchOnWindowFocus={false}
    >
      <AuthProvider>
        <QueryClientProvider client={client}>
          <CapabilityProvider>{children}</CapabilityProvider>
        </QueryClientProvider>
      </AuthProvider>
    </SessionProvider>
  );
}
