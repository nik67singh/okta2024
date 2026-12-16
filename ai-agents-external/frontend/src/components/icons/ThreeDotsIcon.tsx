import React from "react";

export default function ThreeDotsIcon() {
	const s = "20px";
	const style: React.CSSProperties = {
		display: "inline-flex",
		alignItems: "center",
		justifyContent: "center",
		width: s,
		height: s,
	};

	return (
		<span role="status" aria-label="Loading" style={style}>
			<style>{`
				@keyframes threeDotsBounce {
					0%, 80%, 100% { transform: translateY(0); }
					40% { transform: translateY(-6px); }
				}
				.three-dots-container {
					display: inline-flex;
					gap: 6px;
					align-items: center;
					justify-content: center;
				}
				.three-dots-dot {
					width: calc(${s} / 3);
					height: calc(${s} / 3);
					border-radius: 50%;
					background: #ffffff;
					opacity: 1;
					animation: threeDotsBounce 0.9s infinite ease-in-out;
					transform-origin: center center;
					will-change: transform;
					box-sizing: border-box;
				}
				.three-dots-dot:nth-child(1) { animation-delay: 0s; }
				.three-dots-dot:nth-child(2) { animation-delay: 0.15s; }
				.three-dots-dot:nth-child(3) { animation-delay: 0.3s; }
			`}</style>

			<span className="three-dots-container" aria-hidden>
				<span className="three-dots-dot" />
				<span className="three-dots-dot" />
				<span className="three-dots-dot" />
			</span>
		</span>
	);
}
