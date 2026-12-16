import { useState } from "react";

const COOKIE_NAME = "sid_Client";

function getCookieValue(name: string): string | null {
	const key = `${name}=`;
	const cookie = document.cookie
		.split("; ")
		.find((entry) => entry.startsWith(key));

	if (!cookie) {
		return null;
	}

	return cookie.slice(key.length);
}

export default function SignInButton() {
	const [isSignedIn, setIsSignedIn] = useState(() =>
		Boolean(getCookieValue(COOKIE_NAME))
	);

	const handleClick = () => {
		if (getCookieValue(COOKIE_NAME)) {
			document.cookie = `${COOKIE_NAME}=; Max-Age=0; Path=/; SameSite=Lax`;
			setIsSignedIn(false);
			return;
		}

		document.cookie = `${COOKIE_NAME}=a; Path=/; SameSite=Lax`;
		setIsSignedIn(true);
	};

	return (
		<button
			type="button"
			onClick={handleClick}
			style={{
				backgroundColor: "#15161A",
				color: "#FFFFFF",
				border: "none",
				borderRadius: 4,
				padding: "12px 16px",
				lineHeight: 1,
				cursor: "pointer",

			}}
		>
			{isSignedIn ? "Log out" : "Log in"}
		</button>
	);
}
