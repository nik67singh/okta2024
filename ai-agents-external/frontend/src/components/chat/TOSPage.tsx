"use client";
import React, { useState, useRef, useEffect } from "react";
import { motion } from "framer-motion";

type TOSPageProps = {
	onAccept: () => void;
};

const TOSPage: React.FC<TOSPageProps> = ({ onAccept }) => {
	const [hasScrolled, setHasScrolled] = useState(false);
	const [hasAgreed, setHasAgreed] = useState(false);
	const contentRef = useRef<HTMLDivElement>(null);

	useEffect(() => {
		// Check if content is scrollable, if not, allow immediate acceptance
		const checkScrollable = () => {
			if (contentRef.current) {
				const isScrollable =
					contentRef.current.scrollHeight > contentRef.current.clientHeight;
				if (!isScrollable) {
					setHasScrolled(true);
				}
			}
		};

		setTimeout(checkScrollable, 0);

		window.addEventListener("resize", checkScrollable);

		let resizeObserver: ResizeObserver | null = null;
		if (contentRef.current && typeof ResizeObserver !== "undefined") {
			resizeObserver = new ResizeObserver(checkScrollable);
			resizeObserver.observe(contentRef.current);
		}

		return () => {
			window.removeEventListener("resize", checkScrollable);
			if (resizeObserver) {
				resizeObserver.disconnect();
			}
		};
	}, []);

	const handleScroll = (e: React.UIEvent<HTMLDivElement>) => {
		const target = e.target as HTMLDivElement;
		const isNearBottom =
			target.scrollHeight - target.scrollTop - target.clientHeight < 50;
		if (isNearBottom && !hasScrolled) {
			setHasScrolled(true);
		}
	};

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
				Terms of Service
			</h2>

			<div
				ref={contentRef}
				onScroll={handleScroll}
				style={{
					flex: 1,
					overflowY: "auto",
					marginBottom: "20px",
					padding: "16px",
					backgroundColor: "white",
					borderRadius: "8px",
					fontSize: "14px",
					lineHeight: "1.6",
					color: "#333",
				}}
			>
				<p style={{ marginBottom: "16px" }}>
					Hello! I&apos;m the Okta AI Support Agent (Beta), your go-to resource
					for questions about Okta products.
					<br />
					<br />
					Please remember for your security and privacy, do not share any
					Personally Identifiable Information (PII) such as passwords, IP
					addresses, or other details with me.
					<br /> <br />
				</p>
			</div>

			<label
				style={{
					display: "flex",
					alignItems: "center",
					gap: "8px",
					marginBottom: "16px",
					fontSize: "13px",
					color: hasScrolled ? "#333" : "#999",
					cursor: hasScrolled ? "pointer" : "not-allowed",
				}}
			>
				<input
					type="checkbox"
					checked={hasAgreed}
					disabled={!hasScrolled}
					onChange={(e) => setHasAgreed(e.target.checked)}
					style={{
						width: "16px",
						height: "16px",
						cursor: hasScrolled ? "pointer" : "not-allowed",
					}}
				/>
				I have read and agree to the Terms of Service
			</label>

			<motion.button
				onClick={onAccept}
				disabled={!hasAgreed}
				whileHover={hasAgreed ? { scale: 1.02 } : {}}
				whileTap={hasAgreed ? { scale: 0.98 } : {}}
				style={{
					padding: "14px 28px",
					fontSize: "16px",
					fontWeight: 600,
					color: "white",
					backgroundColor: hasAgreed ? "#3F59E4" : "#DBE0FA",
					border: "none",
					borderRadius: "8px",
					cursor: hasAgreed ? "pointer" : "not-allowed",
					transition: "background-color 0.2s ease",
				}}
			>
				Accept Terms of Service
			</motion.button>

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

export default TOSPage;
