import { useEffect, useState } from "react";

export default function useIsMobile(breakpoint = 640): boolean {
	const [isMobile, setIsMobile] = useState(false);

	useEffect(() => {
		try {
			const m =
				typeof window !== "undefined" &&
				window.matchMedia &&
				window.matchMedia(`(max-width: ${breakpoint}px)`);

			const handler = (e: MediaQueryListEvent | MediaQueryList) => {
				setIsMobile((e as any).matches);
			};

			if (m) {
				// initial
				setIsMobile(m.matches);
				// Listen for changes
				if (m.addEventListener) {
					m.addEventListener("change", handler as any);
				} else if ((m as any).addListener) {
					(m as any).addListener(handler);
				}

				return () => {
					if (m.removeEventListener) {
						m.removeEventListener("change", handler as any);
					} else if ((m as any).removeListener) {
						(m as any).removeListener(handler);
					}
				};
			}
		} catch (err) {
			// ignore
		}
	}, [breakpoint]);

	return isMobile;
}
