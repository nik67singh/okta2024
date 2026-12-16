'use client';

import { createContext, FC, ReactNode, useContext } from 'react';

const UserContext = createContext<MeResponse['user'] | null>(null);

export const UserProvider: FC<{
  user: MeResponse['user'];
  children: ReactNode;
}> = ({ user, children }) => (
  <UserContext.Provider value={user}>{children}</UserContext.Provider>
);

export function useUser(): MeResponse['user'] {
  return useContext(UserContext);
}
