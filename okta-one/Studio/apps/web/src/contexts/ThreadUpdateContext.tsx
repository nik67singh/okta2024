"use client";

import React, {
  createContext,
  useContext,
  useState,
  useCallback,
  ReactNode,
} from "react";

interface ThreadUpdateContextType {
  refreshTrigger: number;
  triggerThreadRefresh: () => void;
}

const ThreadUpdateContext = createContext<ThreadUpdateContextType | undefined>(
  undefined,
);

export const ThreadUpdateProvider: React.FC<{ children: ReactNode }> = ({
  children,
}) => {
  const [refreshTrigger, setRefreshTrigger] = useState(0);

  const triggerThreadRefresh = useCallback(() => {
    console.log("🔄 Triggering thread refresh");
    setRefreshTrigger((prev) => prev + 1);
  }, []);

  return (
    <ThreadUpdateContext.Provider
      value={{
        refreshTrigger,
        triggerThreadRefresh,
      }}
    >
      {children}
    </ThreadUpdateContext.Provider>
  );
};

export const useThreadUpdate = (): ThreadUpdateContextType => {
  const context = useContext(ThreadUpdateContext);
  if (context === undefined) {
    throw new Error(
      "useThreadUpdate must be used within a ThreadUpdateProvider",
    );
  }
  return context;
};
