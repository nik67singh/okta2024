import Widget from "./components/chat/ChatWidget";
import CookieConsent from "./components/dev/CookieConsent";
import SignInButton from "./components/dev/SignInButton";
import Summary from "./components/dev/Summary";

export default function App() {
	const env = import.meta.env;
	return (
		<div>
			<div
				style={{
					width: "min(96%, var(--layout-content-width))",
					display: "flex",
					flexDirection: "column",
					alignItems: "flex-end",
					justifyContent: "center",
					textAlign: "left",
					margin: "50px auto",
				}}
			>
				<SignInButton />
			</div>
			{Array.from({ length: 13 }).map((_, index) => (
				<Summary key={index} />
			))}

			<CookieConsent />

			<Widget
				backendEndpoint={env.VITE_BACKEND_URL}
				useSSE={env.VITE_USE_SSE === "true"}
			/>
		</div>
	);
}
