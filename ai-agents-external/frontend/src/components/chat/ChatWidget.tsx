"use client";
import { useState, useRef, useEffect } from "react";
import useIsMobile from "@/hooks/useIsMobile";
import { motion } from "framer-motion";

import ChatWindow, { ChatWindowHandle } from "./ChatWindow";
import ChatIcon from "../icons/ChatIcon";
import checkSalesforceSessionExists from "@/hooks/checkSalesforceSessionExists";
import useUserInfo, { clearUserInfoCache } from "@/hooks/useUserInfo";
import useStatusCheck from "@/hooks/useStatusCheck";
import { TimezoneProvider } from "@/hooks/useTimezone";

interface WidgetProps {
	backendEndpoint: string;
	useSSE: boolean;
	authRedirect?: () => void;
	sfUserId?: string; // optional Salesforce user ID to include in auth flow, if not already determined via cookie
	restrictiveAiTermsPresent?: boolean;
}

export default function Widget({ backendEndpoint, useSSE, authRedirect, sfUserId, restrictiveAiTermsPresent }: WidgetProps) {
	const { loading: statusLoading, reachable } = useStatusCheck(backendEndpoint);

	const [chatOpen, setChatOpen] = useState(false);
	const [messages, setMessages] = useState<Message[]>([]);
	const [conversationId, setConversationId] = useState<string | undefined>(
		undefined,
	);
	const [otSdkRowHeight, setOtSdkRowHeight] = useState(0);

	const [chatStartDate, setChatStartDate] = useState<number>(0);

	const [sfSessionReady, setSfSessionReady] = useState(false);

	useEffect(() => {
		if (chatOpen) {
			setChatIconText("?");
		}

		console.log("chatOpen changed:", chatOpen);
	}, [chatOpen]);

	const [chatIconText, setChatIconText] = useState<string>("?");

	const isMobile = useIsMobile();

	const salesforceSessionExists = checkSalesforceSessionExists(sfUserId);
	const {
		sub,
		email,
		name,
		loggedIn,
		loading: loadingUserInfo,
	} = useUserInfo(`${backendEndpoint}/v1/auth/userinfo`, sfSessionReady);

	useEffect(() => {
		const params = new URLSearchParams(window.location.search);
		if (params.get("chat") === "true") {
			console.log("Auto-opening chat widget due to URL param");
			setChatOpen(true);
		}
		if (loadingUserInfo) {
			return;
		}

		if (salesforceSessionExists && !loggedIn) {
			console.log("[REACT] User not logged in, redirecting to auth");
			if (authRedirect) {
				console.log("[REACT] Calling authRedirect function");
				authRedirect();
			} else {
				window.location.href = `${backendEndpoint}/v1/auth/start`;
			}
		}
	}, [salesforceSessionExists, loggedIn, loadingUserInfo]);

	const chatRef = useRef<ChatWindowHandle | null>(null);

	const messagesKey = `chat_widget:messages`;
	const convKey = `chat_widget:conversationId`;
	const chatStartKey = `chat_widget:chatStartDate`;
	const ttlKey = `chat_widget:ttl`;

	useEffect(() => {
		if (typeof window === "undefined") return;

		let resizeObserver: ResizeObserver | null = null;
		const row = document.querySelector<HTMLDivElement>("div.ot-sdk-row");

		const updateOtSdkRowHeight = () => {
			const nextHeight = row
				? Math.ceil(row.getBoundingClientRect().height)
				: 0;

			console.log("Updating otSdkRowHeight:", nextHeight);
			setOtSdkRowHeight((prev) => (prev === nextHeight ? prev : nextHeight));
		};

		const watchRowElement = () => {
			if (resizeObserver) {
				resizeObserver.disconnect();
				resizeObserver = null;
			}

			if (row && "ResizeObserver" in window) {
				resizeObserver = new ResizeObserver(() => updateOtSdkRowHeight());
				resizeObserver.observe(row);
			}
		};

		const mutationObserver = new MutationObserver(() => {
			watchRowElement();
			updateOtSdkRowHeight();
		});

		watchRowElement();
		updateOtSdkRowHeight();

		if (row) {
			mutationObserver.observe(row, {
				childList: true,
				subtree: true,
			});
		}

		window.addEventListener("resize", updateOtSdkRowHeight);

		return () => {
			window.removeEventListener("resize", updateOtSdkRowHeight);
			mutationObserver.disconnect();
			if (resizeObserver) resizeObserver.disconnect();
		};
	}, []);

	useEffect(() => {
		const storedTTL = localStorage.getItem(ttlKey);
		const now = Date.now();
		const ttlValid =
			storedTTL && !Number.isNaN(Number(storedTTL))
				? Number(storedTTL) > now
				: false;
		const storedConv = ttlValid ? localStorage.getItem(convKey) : null;
		const storedStart = localStorage.getItem(chatStartKey);

		if (!ttlValid) {
			localStorage.removeItem(messagesKey);
			localStorage.removeItem(convKey);
			localStorage.removeItem(ttlKey);
			localStorage.removeItem(chatStartKey);
		}

		if (storedStart) {
			const n = Number(storedStart);
			if (!Number.isNaN(n)) setChatStartDate(n);
		} else {
			setChatStartDate(Date.now());
		}

		const initialize = async () => {
			const active = !!sfUserId;
			console.log(`[ChatWidget] Syncing sf-session: active=${active}, sfUserId=${sfUserId ? "[set]" : "[blank]"}`);
			if (!active) {
				clearUserInfoCache(`${backendEndpoint}/v1/auth/userinfo`);
			}
			try {
				await fetch(`${backendEndpoint}/v1/auth/sf-session?active=${active}`, {
					credentials: "include",
				});
				console.log(`[ChatWidget] sf-session synced`);
			} catch (err) {
				console.warn("[ChatWidget] sf-session sync failed:", err);
			}

			setSfSessionReady(true);

			// 2. Fetch history using the values captured synchronously above.
			if (!storedConv) return;
			try {
				console.log(`[ChatWidget] Fetching chat history for session ${storedConv}`);
				const historyUrl = new URL(`${backendEndpoint}/v1/chat/history`);
				historyUrl.searchParams.set("session_id", storedConv);
				const res = await fetch(historyUrl.toString(), {
					credentials: "include",
				});
				console.log(`[ChatWidget] History response status: ${res.status}`);
				if (!res.ok) {
					setMessages([]);
					setConversationId(undefined);
				} else {
					const historyResponse = await res.json();
					console.log(`[ChatWidget] History: session_id=${historyResponse.session_id}, messages=${historyResponse.messages?.length}`);
					setMessages(historyResponse.messages);
					setConversationId(historyResponse.session_id);
				}
			} catch (error) {
				console.error("[ChatWidget] Fetch history error:", error);
				setMessages([]);
				setConversationId(undefined);
			}
		};

		initialize();
	}, []);

	useEffect(() => {
		try {
			localStorage.setItem(messagesKey, JSON.stringify(messages || []));

			if (conversationId) {
				localStorage.setItem(convKey, conversationId);
			} else {
				localStorage.removeItem(convKey);
			}

			if (chatStartDate !== 0) {
				localStorage.setItem(chatStartKey, String(chatStartDate));
			} else {
				localStorage.removeItem(chatStartKey);
			}
		} catch (err) {
			console.warn("ChatWidget: failed to persist messages", err);
		}
	}, [messages, conversationId, chatStartDate]);

	useEffect(() => {
		if (!(chatOpen && isMobile)) return;

		const scrollY = window.scrollY || window.pageYOffset;
		const prevBody = {
			position: document.body.style.position,
			top: document.body.style.top,
			width: document.body.style.width,
			overflow: document.body.style.overflow,
		};
		const prevHtmlOverflow = document.documentElement.style.overflow;

		document.body.style.position = "fixed";
		document.body.style.top = `-${scrollY}px`;
		document.body.style.width = "100%";
		document.body.style.overflow = "hidden";
		document.documentElement.style.overflow = "hidden";

		return () => {
			document.body.style.position = prevBody.position;
			document.body.style.top = prevBody.top;
			document.body.style.width = prevBody.width;
			document.body.style.overflow = prevBody.overflow;
			document.documentElement.style.overflow = prevHtmlOverflow;
			window.scrollTo(0, scrollY);
		};
	}, [chatOpen, isMobile]);

	function handleClick() {
		setChatOpen((open) => {
			const newOpen = !open;
			// If opening, focus the input on next tick
			if (newOpen) {
				// Delay slightly to allow animation/mount
				setTimeout(() => chatRef.current?.focusInput(), 150);
			}
			return newOpen;
		});
	}

	if (statusLoading || !reachable) {
		return null;
	}

	return (
		<TimezoneProvider>
		<div
			style={{
				...styles.widgetContainer,
				bottom: isMobile ? 24 : 24 + otSdkRowHeight,
			}}
		>
			{/* Chat window: keep mounted to preserve state, animate position for open/close */}
			<motion.div
				initial={false}
				animate={chatOpen ? { y: "0%" } : { y: "100%" }}
				transition={{ type: "tween", stiffness: 300, damping: 30 }}
				style={{
					position: "fixed",
					bottom: otSdkRowHeight,
					zIndex: 9998,
					display: "flex",
					flexDirection: "column",

					right: isMobile ? "50%" : 120,
					left: isMobile ? "50%" : "auto",
					transform: isMobile ? "translateX(-50%)" : "none",
					alignItems: isMobile ? "center" : "flex-end",
					maxWidth: isMobile ? "100%" : "480px",
				}}
			>
				<ChatWindow
					ref={chatRef}
					backendEndpoint={backendEndpoint}
					messages={messages}
					setMessages={setMessages}
					conversationId={conversationId}
					setConversationId={setConversationId}
					chatStartDate={chatStartDate}
					setChatStartDate={setChatStartDate}
					setChatIconText={setChatIconText}
					chatOpen={chatOpen}
					onClose={() => setChatOpen(false)}
					useSSE={useSSE}
					restrictiveAiTermsPresent={restrictiveAiTermsPresent}
				/>
			</motion.div>

			{chatOpen && isMobile && (
				<div
					aria-hidden="true"
					style={styles.overlay}
					onClick={() => setChatOpen(false)}
				/>
			)}

			<button
				aria-label={chatOpen ? "Close chat" : "Open chat"}
				style={styles.widgetButton}
				onClick={handleClick}
			>
				<ChatIcon text={chatIconText} />
			</button>
		</div>
		</TimezoneProvider>
	);
}

const styles = {
	widgetContainer: {
		position: "fixed",
		bottom: 24,
		right: 24,
		zIndex: 9999,
		display: "flex",
		flexDirection: "column",
		alignItems: "flex-end",
		gap: 8,
	} as React.CSSProperties,
	widgetButton: {
		backgroundColor: "#3F59E4",
		width: 49,
		height: 49,
		borderRadius: "50%",
		display: "flex",
		alignItems: "center",
		justifyContent: "center",
		padding: 0,
		color: "#FFFEFA",
		// white inner border
		boxShadow: "inset 0 0 0 1px rgba(255,255,255,1)",
		border: "1px solid #3F59E4",
		outline: "none",
		cursor: "pointer",
	} as React.CSSProperties,
	overlay: {
		position: "fixed",
		top: 0,
		left: 0,
		right: 0,
		bottom: 0,
		backgroundColor: "rgba(0,0,0,0.35)",
		zIndex: 9997,
	} as React.CSSProperties,
};
