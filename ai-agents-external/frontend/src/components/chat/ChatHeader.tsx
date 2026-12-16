import React, { useRef, useState, useEffect } from "react";
import Kebab from "../icons/Kebab";
import ChevronDown from "../icons/ChevronDown";

type ChatHeaderProps = {
	onClose: () => void;
	onResetChat: () => void;
	onRequestTranscriptTxt: () => void;
};

export default function ChatHeader({
	onClose,
	onResetChat,
	onRequestTranscriptTxt,
}: ChatHeaderProps) {
	const [menuOpen, setMenuOpen] = useState(false);
	const menuRef = useRef<HTMLDivElement | null>(null);
	const kebabRef = useRef<HTMLDivElement | null>(null);
	const [kebabHovered, setKebabHovered] = useState(false);
	const [chevHovered, setChevHovered] = useState(false);

	// useEffect(() => {
	useEffect(() => {
		function handlePointerDown(e: PointerEvent) {
			const target = e.target as Node | null;
			// If menu exists and pointer event is outside both menu and kebab button, close it
			if (
				menuRef.current &&
				kebabRef.current &&
				target &&
				!menuRef.current.contains(target) &&
				!kebabRef.current.contains(target)
			) {
				setMenuOpen(false);
			}
		}

		document.addEventListener("pointerdown", handlePointerDown);

		return () => document.removeEventListener("pointerdown", handlePointerDown);
	}, []);

	return (
		<div style={headerStyle}>
			<div style={leftIconStyle}>
				<div
					ref={kebabRef}
					style={{
						...kebabWrapperBase,
						background: kebabHovered ? "rgba(255,255,255,0.08)" : "transparent",
					}}
					onClick={() => setMenuOpen((s) => !s)}
					onPointerDown={(e) => e.stopPropagation()}
					onMouseEnter={() => setKebabHovered(true)}
					onMouseLeave={() => setKebabHovered(false)}
					role="button"
					aria-label="Open menu"
					tabIndex={0}
					onKeyDown={(e) => {
						if (e.key === "Enter" || e.key === " ") setMenuOpen((s) => !s);
					}}
				>
					<Kebab />
				</div>

				{menuOpen && (
					<div
						style={menuContainerStyle}
						ref={menuRef}
						onPointerDown={(e) => e.stopPropagation()}
					>
						<div
							style={menuItemStyle}
							onClick={() => {
								setMenuOpen(false);
								onRequestTranscriptTxt();
							}}
						>
							Download chat transcript
						</div>
						<div style={menuDivider} />
						<div
							style={menuItemStyle}
							onClick={() => {
								setMenuOpen(false);
								onResetChat();
							}}
						>
							Reset chat
						</div>
					</div>
				)}
			</div>

			<div style={titleContainerStyle}>
				<div style={titleStyle}>Okta Support Agent (Beta)</div>
			</div>
			<div style={rightIconStyle}>
				<div
					onClick={onClose}
					style={{
						...iconButtonStyle,
						background: chevHovered ? "rgba(255,255,255,0.08)" : "transparent",
					}}
					onMouseEnter={() => setChevHovered(true)}
					onMouseLeave={() => setChevHovered(false)}
					role="button"
					aria-label="Close chat"
					tabIndex={0}
					onKeyDown={(e) => {
						if (e.key === "Enter" || e.key === " ") onClose();
					}}
				>
					<ChevronDown />
				</div>
			</div>
		</div>
	);
}

const headerStyle: React.CSSProperties = {
	maxWidth: 480,
	width: "90vw",
	height: 42,
	borderRadius: "6px 6px 0 0",
	background: "linear-gradient(92deg, #3F59E4 -1.9%, #CFD6F8 227.68%)",
	boxShadow: "0 4px 4px 0 rgba(0, 0, 0, 0.25)",
	display: "flex",
	alignItems: "center",
	justifyContent: "space-between",
	userSelect: "none",
	WebkitUserSelect: "none",
	MozUserSelect: "none",
	msUserSelect: "none",
};

const titleContainerStyle: React.CSSProperties = {
	display: "flex",
	flex: 1,
	justifyContent: "flex-start",
	alignItems: "center",
	paddingLeft: 30,
};

const titleStyle: React.CSSProperties = {
	font: "var(--primary-font-inter-size-16)",
	color: "#FFFFFF",
	textAlign: "left",
};

const leftIconStyle: React.CSSProperties = {
	display: "flex",
	alignItems: "center",
	marginLeft: 12,
};

const rightIconStyle: React.CSSProperties = {
	display: "flex",
	alignItems: "center",
	marginRight: 6,
};

const iconButtonStyle: React.CSSProperties = {
	display: "flex",
	alignItems: "center",
	justifyContent: "center",
	width: 40,
	height: 40,
	borderRadius: 8,
	cursor: "pointer",
	transition: "background 150ms ease, transform 120ms ease",
};

const kebabWrapperBase: React.CSSProperties = {
	...iconButtonStyle,
	position: "relative",
};

const menuContainerStyle: React.CSSProperties = {
	position: "absolute",
	top: 44,
	// align the menu to the full header width
	width: 200,
	background: "#FFFFFF",
	boxShadow: "0 4px 8px rgba(0,0,0,0.12)",
	borderRadius: 6,
	overflow: "hidden",
	zIndex: 10001,
	userSelect: "none",
	WebkitUserSelect: "none",
	MozUserSelect: "none",
	msUserSelect: "none",
};

const menuItemStyle: React.CSSProperties = {
	padding: "10px 14px",
	cursor: "pointer",
	color: "#111827",
	font: "var(--primary-font-inter-size-14)",
	userSelect: "none",
	WebkitUserSelect: "none",
	MozUserSelect: "none",
	msUserSelect: "none",
};

const menuDivider: React.CSSProperties = {
	height: 1,
	background: "#E5E7EB",
};
