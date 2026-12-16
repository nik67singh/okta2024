import { useState } from "react";

export default function CookieConsent() {
	const [isVisible, setIsVisible] = useState(true);

	const handleAcceptAll = () => {
		console.log("POC: Accept All clicked");
		setIsVisible(false);
	};

	const handleRequiredOnly = () => {
		console.log("POC: Required Only clicked");
		setIsVisible(false);
	};

	if (!isVisible) {
		return null;
	}

	return (
		<div
			className="ot-sdk-row"
			style={{
				position: "fixed",
				left: 0,
				right: 0,
				bottom: 0,
				zIndex: 2147483647,
				background: "#ececef",
				borderTop: "1px solid #d2d6dc",
				padding: "20px 24px",
			}}
		>
			<div
				style={{
					maxWidth: "1440px",
					margin: "0 auto",
					display: "flex",
					alignItems: "center",
					gap: "16px",
					justifyContent: "space-between",
					flexWrap: "wrap",
				}}
			>
				<div
					style={{
						margin: 0,
						fontSize: "15px",
						lineHeight: 1.45,
						color: "#1f2937",
						maxWidth: "860px",
					}}
				>
					<p id="onetrust-policy-text">
						We use cookies to provide the best website experience and to help
						understand marketing efforts. We may also share data with ad
						partners to reach potential customers across the web. To learn more,
						visit our Privacy Policy Click here for Your Privacy Choices. You
						may also opt out of this sharing by signaling your preference via
						GPC, applicable only to the browser signaling the opt-out.
					</p>
				</div>

				<div
					style={{
						display: "flex",
						gap: "12px",
						flexWrap: "wrap",
					}}
				>
					<button
						onClick={handleRequiredOnly}
						id="onetrust-reject-all-handler"
						style={{
							padding: "14px 24px",
							borderRadius: "10px",
							border: "none",
							background: "#111827",
							color: "#ffffff",
							fontSize: "13px",
							cursor: "pointer",
							minWidth: "250px",
						}}
					>
						Required Only
					</button>
					<button
						onClick={handleAcceptAll}
						id="onetrust-accept-btn-handler"
						style={{
							padding: "14px 24px",
							borderRadius: "10px",
							border: "none",
							background: "#111827",
							color: "#ffffff",
							fontSize: "13px",
							cursor: "pointer",
							minWidth: "250px",
						}}
					>
						Accept All
					</button>
				</div>
			</div>
		</div>
	);
}
