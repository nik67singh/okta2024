'use client';

import { createContext, FC, ReactNode, useContext, useState } from 'react';

interface PendingTitleContextValue {
  pendingTitleThreadId: string | null;
  setPendingTitleThreadId: (id: string | null) => void;
}

const PendingTitleContext = createContext<PendingTitleContextValue | null>(
  null
);

export const PendingTitleProvider: FC<{ children: ReactNode }> = ({
  children,
}) => {
  const [pendingTitleThreadId, setPendingTitleThreadId] = useState<
    string | null
  >(null);
  return (
    <PendingTitleContext.Provider
      value={{ pendingTitleThreadId, setPendingTitleThreadId }}
    >
      {children}
    </PendingTitleContext.Provider>
  );
};

export function usePendingTitle() {
  const ctx = useContext(PendingTitleContext);
  if (!ctx)
    throw new Error(
      'usePendingTitle must be used within a PendingTitleProvider'
    );
  return ctx;
}
