import React from "react";

const RestrictedAiPage: React.FC = () => {
	return (
		<div
			style={{
				flex: 1,
				display: "flex",
				flexDirection: "column",
				padding: "24px",
				overflow: "hidden",
			}}
		>
			<h2
				style={{
					fontSize: "22px",
					fontWeight: 600,
					marginBottom: "16px",
					color: "#1e1e1e",
				}}
			>
				AI Assistance Unavailable
			</h2>

			<div
				style={{
					flex: 1,
					padding: "16px",
					backgroundColor: "white",
					borderRadius: "8px",
					fontSize: "14px",
					lineHeight: "1.6",
					color: "#333",
				}}
			>
				<p>
					AI assistance isn't enabled for your account. Contact your IT team
					for access questions.
				</p>
			</div>

			<p
				style={{
					marginTop: "41px",
					color: "rgba(0, 0, 0, 0.60)",
					textAlign: "center",
					fontFamily: "Aeonik",
					fontSize: "11px",
					fontStyle: "normal",
					fontWeight: 400,
					lineHeight: "17px",
					letterSpacing: "0.22px",
				}}
			>
				<a
					href="https://www.okta.com/legal/privacy-policy/"
					target="_blank"
					rel="noopener noreferrer"
					style={{
						color: "#3F59E4",
						fontFamily: "Aeonik",
						fontSize: "11px",
						fontStyle: "normal",
						fontWeight: 400,
						lineHeight: "17px",
						letterSpacing: "0.22px",
						textDecoration: "none",
					}}
				>
					Okta Privacy Policy
				</a>
				{" "}and{" "}
				<a
					href="https://www.okta.com/legal/terms-of-service/"
					target="_blank"
					rel="noopener noreferrer"
					style={{
						color: "#3F59E4",
						fontFamily: "Aeonik",
						fontSize: "11px",
						fontStyle: "normal",
						fontWeight: 400,
						lineHeight: "17px",
						letterSpacing: "0.22px",
						textDecoration: "none",
					}}
				>
					Terms of Service
				</a>
				{" "}apply
			</p>
		</div>
	);
};

export default RestrictedAiPage;
