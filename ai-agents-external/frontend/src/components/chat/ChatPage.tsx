import React, {
	forwardRef,
	useImperativeHandle,
	useRef,
	useState,
	useEffect,
} from "react";
import { motion } from "framer-motion";
import MessageContainer from "./MessageContainer";
import Send from "../icons/Send";
import Stop from "../icons/Stop";
import ThreeDotsIcon from "../icons/ThreeDotsIcon";

import { getIntroMessage } from "../../util/introMessage";
import JoinedAlert from "./JoinedAlert";

type ChatPageProps = {
	backendEndpoint: string;
	messages: Message[];
	setMessages: React.Dispatch<React.SetStateAction<Message[]>>;
	conversationId: string | undefined;
	setConversationId: React.Dispatch<React.SetStateAction<string | undefined>>;
	setChatIconText: React.Dispatch<React.SetStateAction<string>>;
	chatOpen: boolean;
	chatStartDate: number;
	useSSE: boolean;
	disableTextArea: boolean;
	setDisableTextArea: React.Dispatch<React.SetStateAction<boolean>>;
};

export type ChatPageHandle = {
	focusInput: () => void;
};

const ChatPage = forwardRef<ChatPageHandle, ChatPageProps>(
	function ChatPage(props, ref) {
		const {
			messages,
			setMessages,
			conversationId,
			setConversationId,
			backendEndpoint,
			setChatIconText,
			chatOpen,
			chatStartDate,
			useSSE,
			disableTextArea,
			setDisableTextArea,
		} = props;

		// Local UI state moved from ChatWindow
		const [input, setInput] = useState("");
		const textAreaRef = useRef<HTMLTextAreaElement | null>(null);
		const [loading, setLoading] = useState<boolean>(false);
		const abortControllerRef = useRef<AbortController | null>(null);
		const [stopped, setStopped] = useState<boolean>(false);
		const listRef = useRef<HTMLDivElement | null>(null);
		const isAtBottomRef = useRef<boolean>(true);

		// Keep a ref to the latest `chatOpen` so async handlers see the current value
		const chatOpenRef = useRef<boolean>(chatOpen);
		useEffect(() => {
			chatOpenRef.current = chatOpen;
		}, [chatOpen]);

		// Scroll to bottom the first time the chat is opened
		const openedOnceRef = useRef<boolean>(false);
		useEffect(() => {
			if (!chatOpen || openedOnceRef.current) return;

			// Delay slightly to allow mount/animation to complete before measuring
			const t = setTimeout(() => {
				const el = listRef.current;
				if (el) {
					try {
						// Jump instantly to the bottom on first open (no smooth animation)
						el.scrollTop = el.scrollHeight;
					} catch (e) {}
				}
				openedOnceRef.current = true;
			}, 150);

			return () => clearTimeout(t);
		}, [chatOpen]);

		// Intro animation: only play when the chat list becomes visible, and only once per page load
		const [showIntroAnimation, setShowIntroAnimation] =
			useState<boolean>(false);
		const introPlayedRef = useRef<boolean>(false);
		const [introKey, setIntroKey] = useState<number>(0);

		useEffect(() => {
			const el = listRef.current;
			if (!el) return;
			if (introPlayedRef.current) return;

			const io = new IntersectionObserver((entries) => {
				for (const entry of entries) {
					if (entry.isIntersecting && !introPlayedRef.current) {
						setShowIntroAnimation(true);
						introPlayedRef.current = true;
						io.disconnect();
						return;
					}
				}
			});

			io.observe(el);

			return () => {
				io.disconnect();
			};
		}, [messages.length]);

		// Track previous messages length so we can detect a reset (non-empty -> empty)
		const prevMessagesLenRef = useRef<number>(messages.length);

		useEffect(() => {
			const prev = prevMessagesLenRef.current;

			// If messages transitioned from non-empty to empty, replay the intro immediately.
			if (messages.length === 0 && prev > 0) {
				introPlayedRef.current = true; // avoid IO running alongside this immediate replay
				setShowIntroAnimation(true);
				setIntroKey((k) => k + 1); // force remount of the motion element so the animation re-runs
				setStopped(false);
			}

			prevMessagesLenRef.current = messages.length;
		}, [messages.length]);

		// used to determine if a message should be animated.
		const [messageSent, setMessageSent] = useState<boolean>(false);

		useImperativeHandle(ref, () => ({
			focusInput: () => {
				if (textAreaRef.current) {
					textAreaRef.current.focus();
					textAreaRef.current.select();
				}
			},
		}));

		async function processSSEStream(reader: ReadableStreamDefaultReader, signal: AbortSignal) {
			const decoder = new TextDecoder();
			let buffer = "";

			// Resolves the abort signal as a rejecting promise so we can race it
			// against reader.read(). This ensures the loop exits immediately when
			// stop is pressed even if the underlying TCP connection (e.g. behind
			// API Gateway / CloudFront) stays open and keeps delivering bytes.
			const abortPromise = new Promise<never>((_, reject) => {
				if (signal.aborted) {
					reject(new DOMException("The operation was aborted.", "AbortError"));
					return;
				}
				signal.addEventListener(
					"abort",
					() => reject(new DOMException("The operation was aborted.", "AbortError")),
					{ once: true },
				);
			});

			try {
				while (true) {
					const { done, value } = await Promise.race([reader.read(), abortPromise]);
					if (done) break;

					buffer += decoder.decode(value, { stream: true });
					const lines = buffer.split("\n");
					buffer = lines.pop() || "";

					let currentEvent = "";

					for (const line of lines) {
						if (line.startsWith("event:")) {
							currentEvent = line.slice(6).trim();
						} else if (line.startsWith("data:") && currentEvent) {
							const dataStr = line.slice(5).trim();
							try {
								const data = JSON.parse(dataStr);

								if (currentEvent === "batch") {
									const { messages, session_id } = data as SSEBatchEvent;
									setConversationId(session_id);

									const message = messages.join("");

									setLoading(false);

									setMessages((m) => {
										const updated = [...m];
										const idx = updated.length - 1;
										if (idx >= 0 && updated[idx]) {
											updated[idx] = {
												...updated[idx],
												text: updated[idx].text + message,
											};
										}

										return updated;
									});
								} else if (currentEvent === "done") {
									// noop for now
								}
							} catch (parseErr) {
								// If JSON parse fails, skip this event
								if (parseErr instanceof SyntaxError) {
									console.warn("SSE parse error:", dataStr);
								} else {
									throw parseErr;
								}
							}
							currentEvent = "";
						} else if (line.trim() === "") {
							// Empty line resets event context per SSE spec
							currentEvent = "";
						}
					}
				}
			} finally {
				reader.cancel().catch(() => {});
			}
		}

		function handleStop() {
			if (abortControllerRef.current) {
				abortControllerRef.current.abort();
			}
			setLoading(false);
			setDisableTextArea(false);
			setStopped(true);
		}

		function processMessage(): boolean {
			if (disableTextArea) return false;

			const text = input.trim();
			if (!text) return false;

			setStopped(false);

			const userMsg: Message = {
				timestamp: Date.now(),
				author: "user",
				text,
			};

			setMessages((m) => [...m, userMsg]);

			// Update TTL to 24 hours from now whenever the user sends a new message
			const ttl = Date.now() + 24 * 60 * 60 * 1000; // 1 day
			try {
				localStorage.setItem("chat_widget:ttl", String(ttl));
			} catch (err) {
				// localStorage may be unavailable (privacy mode, blocked, quota exceeded).
				// Log and continue without preventing message send.
				console.warn("Failed to update chat_widget TTL in localStorage:", err);
			}

			setInput("");
			if (textAreaRef.current) textAreaRef.current.style.height = "32px";
			setMessageSent(true);

			return true;
		}

		async function onSendMessage() {
			if (!processMessage()) return;
			const text = input.trim();

			const chatRequestBody: ChatRequest = {
				message: text,
				session_id: conversationId,
				metadata: {
					user_agent: navigator.userAgent,
					language: navigator.language,
				},
			};

			setLoading(true);
			setDisableTextArea(true);

			const controller = new AbortController();
			abortControllerRef.current = controller;

			try {
				let res = await fetch(`${backendEndpoint}/v1/chat/wait`, {
					method: "POST",
					headers: {
						"Content-Type": "application/json",
					},
					credentials: "include",
					body: JSON.stringify(chatRequestBody),
					signal: controller.signal,
				});

				if (!res.ok) {
					const bodyText = await res.text().catch(() => "");
					throw new Error(`Request failed: ${res.status} ${bodyText}`);
				}

				const data: ChatResponse = await res.json();

				console.log("msg received", chatOpenRef.current);
				if (!chatOpenRef.current) {
					console.log("chat is closed, updating icon");
					setChatIconText("1");
				}

				const newConversationId = data.session_id;
				setConversationId(newConversationId);

				const botMsg: Message = {
					author: "bot",
					text: data.messages.join(""),
					sources:
						data.metadata?.source_docs?.map((doc) => ({
							link: doc.link,
							title: doc.title,
						})) || [],
				};
				setMessages((m) => [...m, botMsg]);
			} catch (err) {
				if ((err as Error)?.name === "AbortError") return;
				console.error("sendMessage error:", err);
				const botMsg: Message = {
					author: "bot",
					text: "I don't have that specific information available right now, alternatively you can create a case here: [https://support.okta.com/help/s/opencase](https://support.okta.com/help/s/opencase).",
					sources: [],
				};
				setMessages((m) => [...m, botMsg]);
			} finally {
				setLoading(false);
			}
		}

		async function onSendMessageSSE() {
			if (!processMessage()) return;
			const text = input.trim();

			const chatRequestBody: SSERequest = {
				message: text,
				session_id: conversationId,
				metadata: {
					user_agent: navigator.userAgent,
					language: navigator.language,
				},
			};

			setLoading(true);
			setDisableTextArea(true);

			const controller = new AbortController();
			abortControllerRef.current = controller;

			try {
				let res = await fetch(`${backendEndpoint}/v1/chat/stream`, {
					method: "POST",
					headers: {
						"Content-Type": "application/json",
					},
					credentials: "include",
					body: JSON.stringify(chatRequestBody),
					signal: controller.signal,
				});

				if (!res.ok) {
					const bodyText = await res.text().catch(() => "");
					throw new Error(`Request failed: ${res.status} ${bodyText}`);
				}

				setMessages((m) => {
					return [...m, { author: "bot", text: "", sources: [] }];
				});

				const reader = res.body!.getReader();

				await processSSEStream(reader, controller.signal);
				console.log("SSE stream complete", chatOpenRef.current);
				if (!chatOpenRef.current) {
					console.log("chat is closed, updating icon");
					setChatIconText("1");
				}
			} catch (err) {
				if ((err as Error)?.name === "AbortError") return;
				console.error("sendMessage sse error:", err);
				const botMsg: Message = {
					author: "bot",
					text: "I don't have that specific information available right now, alternatively you can create a case here: [https://support.okta.com/help/s/opencase](https://support.okta.com/help/s/opencase).",
					sources: [],
				};
				setMessages((m) => [...m, botMsg]);
			} finally {
				setLoading(false);
			}
		}

		const handleSend = useSSE ? onSendMessageSSE : onSendMessage;

		// Resize the textarea to fit its content
		function resizeTextarea() {
			const ta = textAreaRef.current;
			if (!ta) return;
			ta.style.height = "auto";

			// Compute the new height from scrollHeight but clamp to the min/max
			let newHeight = ta.scrollHeight;

			// Add a small tolerance to avoid expanding due to fractional pixels
			const TOLERANCE = 3;

			const minHeight = 32;
			const maxHeight = 160;

			if (newHeight < minHeight + TOLERANCE) newHeight = minHeight;
			if (newHeight > maxHeight) newHeight = maxHeight;

			// Show vertical scrollbar only when content reaches max height
			if (newHeight >= maxHeight) {
				ta.style.overflowY = "auto";
			} else {
				ta.style.overflowY = "hidden";
			}

			// Only apply the new height if it meaningfully differs to avoid flicker
			if (Math.abs(ta.clientHeight - newHeight) > TOLERANCE) {
				ta.style.height = `${newHeight}px`;
			}
		}

		useEffect(() => {
			resizeTextarea();
		}, [input]);

		function isUserNearBottom(el: HTMLDivElement, threshold: number) {
			const distanceFromBottom =
				el.scrollHeight - (el.scrollTop + el.clientHeight);
			return distanceFromBottom <= threshold;
		}

		function scrollToBottom(el: HTMLDivElement) {
			el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
		}

		useEffect(() => {
			const el = listRef.current;
			if (!el) return;

			const onWheel = () => {
				isAtBottomRef.current = isUserNearBottom(el, 10);
			};

			const onScroll = () => {
				if (!isAtBottomRef.current) {
					isAtBottomRef.current = isUserNearBottom(el, 15);
				}
			};

			el.addEventListener("wheel", onWheel, { passive: true });
			onWheel();

			el.addEventListener("scroll", onScroll, { passive: true });

			return () => {
				el.removeEventListener("wheel", onWheel);
				el.removeEventListener("scroll", onScroll);
			};
		}, []);

		useEffect(() => {
			const el = listRef.current;
			if (!el) return;
			const node = el as HTMLDivElement;

			let previousScrollHeight = node.scrollHeight;
			let rafId: number | null = null;

			function handlePotentialChange() {
				if (rafId != null) return;
				rafId = window.requestAnimationFrame(() => {
					rafId = null;
					try {
						if (
							node.scrollHeight > previousScrollHeight &&
							isAtBottomRef.current
						) {
							scrollToBottom(node);
						}
						previousScrollHeight = node.scrollHeight;
					} catch (e) {}
				});
			}

			let ro: ResizeObserver | null = null;
			if (typeof ResizeObserver !== "undefined") {
				ro = new ResizeObserver(handlePotentialChange);
				ro.observe(node);
			}

			const mo = new MutationObserver((mutations) => {
				for (const m of mutations) {
					if (
						m.type === "childList" &&
						(m.addedNodes.length || m.removedNodes.length)
					) {
						handlePotentialChange();
						return;
					}
					if (m.type === "characterData") {
						handlePotentialChange();
						return;
					}
				}
			});

			mo.observe(node, {
				childList: true,
				subtree: true,
				characterData: true,
			});

			return () => {
				if (ro) ro.disconnect();
				mo.disconnect();
				if (rafId != null) window.cancelAnimationFrame(rafId);
			};
		}, []);

		useEffect(() => {
			const el = listRef.current;
			if (!el) return;

			if (loading) {
				scrollToBottom(el);
			}
		}, [loading]);

		function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
			if (e.key === "Enter" && !e.shiftKey) {
				e.preventDefault();
				handleSend();
			}
		}

		return (
			<>
				<style>{`
                .retrievingGradientText {
                    background: transparent;
                    text-shadow: 0 1px 0 rgba(255,255,255,0.6), 0 2px 6px rgba(0,0,0,0.08);
                    font-weight: 600;
                }

                @keyframes retrievingGradient {
                    0% { background-position: 200% 50%; }
                    100% { background-position: 0% 50%; }
                }
                .retrievingGradientText {
                    font: var(--primary-font-size-14);
                    background: linear-gradient(90deg, #3F59E4 0%, #000 100%);
                    background-size: 200% 200%;
                    -webkit-background-clip: text;
                    background-clip: text;
                    -webkit-text-fill-color: transparent;
                    color: transparent;
                    animation: retrievingGradient 2.5s linear infinite;
                    
                }
                
                .pseudo-textarea::placeholder {
                    color: #6E6E6E;
                    font-size: 14px;
                }
                `}</style>

				<div ref={listRef} style={listStyle} className="hide-scrollbar">
					<JoinedAlert timestamp={chatStartDate} />

					{/* Intro: play animation once when chat becomes visible */}
					{showIntroAnimation && (
						<motion.div
							key={introKey}
							initial={
								showIntroAnimation && messages.length === 0
									? { opacity: 0, y: 10 }
									: { opacity: 1, y: 0 }
							}
							animate={{ opacity: 1, y: 0 }}
							transition={{ duration: 1.0, ease: "easeOut" }}
						>
							<MessageContainer
								message={getIntroMessage(chatStartDate)}
								onFinished={() => {}}
								animateMessage={false}
							/>
						</motion.div>
					)}

					{messages.map((m, index) => {
						if (m.text.length === 0) {
							return null;
						}

						return (
							<MessageContainer
								animateMessage={messageSent && index === messages.length - 1}
								frozen={stopped && index === messages.length - 1}
								key={index}
								message={m}
								onFinished={() => {
									// Update timestamp for the message and re-enable textarea
									if (typeof setMessages === "function") {
										setMessages((msgs) => {
											const updatedMsgs = [...msgs];
											const msgToUpdate = updatedMsgs[index];
											if (msgToUpdate && !msgToUpdate.timestamp) {
												msgToUpdate.timestamp = Date.now();
											}
											return updatedMsgs;
										});
									}

									// Guard: don't re-enable textarea if a new request has already
									// started (i.e. this is a stale onFinished from a stopped message).
									if (index === messages.length - 1) {
										setDisableTextArea(false);
										if (isAtBottomRef.current) {
											const el = listRef.current;
											if (el) scrollToBottom(el);
										}
									}
								}}
							/>
						);
					})}

					{stopped && (
						<div
							style={{
								paddingLeft: 64,
								paddingBottom: 8,
								fontSize: 14,
								fontFamily: "Aeonik-Regular",
								fontStyle: "italic",
								color: "#6E6E6E",
								lineHeight: 1.6,
							}}
						>
							You stopped this response
						</div>
					)}

					{loading && (
						<motion.div
							style={{ ...messageContainerStyle }}
							initial={{ opacity: 0, y: 12 }}
							animate={{ opacity: 1, y: 0 }}
							transition={{ duration: 0.28, ease: "easeOut" }}
						>
							<div style={avatarGutterStyle}>
								<div style={{ ...botAvatarWrapperStyle, alignSelf: "center" }}>
									<div style={threeDotWrapperStyle}>
										<ThreeDotsIcon />
									</div>
								</div>
							</div>

							<div style={{ flex: 1, display: "flex", alignItems: "center" }}>
								<div style={{ display: "flex", flexDirection: "column" }}>
									<div
										style={{ position: "relative", display: "inline-block" }}
									>
										<div style={retrievingBubbleStyle}>
											<span className="retrievingGradientText">Thinking</span>
										</div>
									</div>
								</div>
							</div>
						</motion.div>
					)}
				</div>

				<div style={inputContainer}>
					<textarea
						className="pseudo-textarea"
						placeholder="Type your message"
						value={input}
						ref={textAreaRef}
						onChange={(e) => setInput(e.target.value)}
						onKeyDown={handleKeyDown}
						style={textAreaStyle}
						rows={1}
					/>

					{disableTextArea ? (
						<button onClick={handleStop} style={stopButtonStyle}>
							<Stop />
						</button>
					) : (
						<button
							onClick={handleSend}
							disabled={!input.trim()}
							style={{
								...sendButtonStyle,
								...(input.trim()
									? {}
									: { background: "#9DAAF1", cursor: "not-allowed" }),
							}}
						>
							<div style={iconWrapperStyle}>
								<Send size={32} />
							</div>
						</button>
					)}
				</div>
				<div
					style={{
						display: "flex",
						height: "34px",
						flexDirection: "column",
						justifyContent: "center",
					}}
				>
					<span
						style={{
							color: "#808080",
							textAlign: "center",
							fontFamily: "Aeonik",
							fontSize: "9px",
							fontStyle: "normal",
							fontWeight: 400,
							lineHeight: "normal",
							letterSpacing: "0.18px",
						}}
					>
						AI responses may contain errors. Verify important information.
					</span>
				</div>
			</>
		);
	},
);

const listStyle: React.CSSProperties = {
	flex: 1,
	padding: 16,
	overflowY: "auto",
	background: "transparent",
	display: "flex",
	flexDirection: "column",
	gap: 22,
};

const messageContainerStyle: React.CSSProperties = {
	display: "flex",
	padding: "12px 8px",
	alignItems: "flex-end",
	marginBottom: 16,
};

const inputContainer: React.CSSProperties = {
	padding: "10px 10px 0 10px",
	display: "flex",
	gap: 8,
	alignItems: "center",
};

const textAreaStyle: React.CSSProperties = {
	flex: 1,
	padding: "6px 10px",
	minHeight: 32,
	maxHeight: 160,
	resize: "none",
	overflowY: "hidden",
	borderRadius: 6,
	border: "1px solid #CCC",
	background: "rgba(255, 255, 255, 0.50)",
	backdropFilter: "blur(20px)",
	lineHeight: "18px",
	boxSizing: "border-box",
	font: "var(--primary-font-inter-size-14)",
	color: "#000000",
};

const stopButtonStyle: React.CSSProperties = {
	background: "var(--color-brand-raw-sky)",
	color: "white",
	border: "none",
	padding: 0,
	height: 32,
	width: 32,
	borderRadius: 6,
	display: "flex",
	alignItems: "center",
	justifyContent: "center",
	cursor: "pointer",
	overflow: "hidden",
};

const sendButtonStyle: React.CSSProperties = {
	background: "var(--color-brand-raw-sky)",
	color: "white",
	border: "none",
	padding: "0 12px",
	height: 32,
	width: 32,
	borderRadius: 6,
	display: "flex",
	alignItems: "center",
	justifyContent: "center",
	cursor: "pointer",
	font: "var(--primary-font-inter-size-14)",
	overflow: "visible",
};

const iconWrapperStyle: React.CSSProperties = {
	display: "flex",
	alignItems: "center",
	justifyContent: "center",
	overflow: "visible",
	lineHeight: 0,
	marginRight: 4,
};

const botAvatarWrapperStyle: React.CSSProperties = {
	width: 42,
	height: 42,
	background: "#3F59E4",
	display: "flex",
	borderRadius: "50%",
	alignItems: "center",
	justifyContent: "center",
	boxShadow: "0 2px 6px rgba(0,0,0,0.12)",
	flex: "0 0 42px",
	marginRight: 8,
	marginLeft: 0,
};

const avatarGutterStyle: React.CSSProperties = {
	width: 56,
	display: "flex",
	alignItems: "flex-end",
	justifyContent: "flex-start",
	height: "100%",
};

const retrievingBubbleStyle: React.CSSProperties = {
	padding: "10px 12px",
	maxWidth: "100%",
	marginLeft: -15,
};

const threeDotWrapperStyle: React.CSSProperties = {
	width: 20,
	height: 20,
	display: "flex",
	alignItems: "center",
	justifyContent: "center",
};

export default ChatPage;
