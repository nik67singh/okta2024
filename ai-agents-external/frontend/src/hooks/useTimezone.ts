import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { createElement } from "react";

const TimezoneCtx = createContext<string>(
    Intl.DateTimeFormat().resolvedOptions().timeZone
);

export function TimezoneProvider({ children }: { children: ReactNode }) {
    const [tz, setTz] = useState(() => Intl.DateTimeFormat().resolvedOptions().timeZone);

    useEffect(() => {
        const check = () => {
            const next = Intl.DateTimeFormat().resolvedOptions().timeZone;
            setTz(prev => prev === next ? prev : next);
        };
        document.addEventListener("visibilitychange", check);
        return () => document.removeEventListener("visibilitychange", check);
    }, []);

    return createElement(TimezoneCtx.Provider, { value: tz }, children);
}

/** Returns the current OS timezone (IANA string). Updates when the user switches back to the tab after a timezone change. */
export function useTimezone(): string {
    return useContext(TimezoneCtx);
}
