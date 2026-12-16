import { useCallback, useEffect, useState } from "react";

function hasCookie(cookieName: string): boolean {
	if (typeof document === "undefined") {
		return false;
	}

	const cookiePrefix = `${cookieName}=`;
	return document.cookie
		.split(";")
		.map((item) => item.trim())
		.some((item) => item.startsWith(cookiePrefix));
}

// so, when a user is signed in on the support page, they will have the cookie sid_Client. This hook checks if that cookie exists
export default function useHasSalesforceCookie(cookieName = "sid_Client") {
	const [hasSalesforceCookie, setHasSalesforceCookie] = useState(false);

	const refreshHasSalesforceCookie = useCallback(() => {
		setHasSalesforceCookie(hasCookie(cookieName));
	}, [cookieName]);

	useEffect(() => {
		refreshHasSalesforceCookie();
	}, [refreshHasSalesforceCookie]);

	return {
		hasSalesforceCookie,
		refreshHasSalesforceCookie,
	};
}
