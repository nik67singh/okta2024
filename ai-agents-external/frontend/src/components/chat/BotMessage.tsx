import { useEffect, useState, useRef, useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { motion } from "framer-motion";
import { webStyles } from "./styles/chatStyles";

type BotMessageProps = {
	message: Message;
	animated: boolean;
	onFinished: () => void; // to notify when message rendering is complete. used to append timestamp
	frozen?: boolean; // freeze the typewriter at its current character without jumping to the end
};

interface MarkerPair {
	openPos: number;
	markerLen: number;
	closePos: number | null; // null = no closing marker found in the full text
}

// Parse the full message text once to build a list of emphasis marker pairs.
// O(n) — runs once per message via useMemo, never on each animation tick.
// Skips list bullets (* followed by space at line start), escaped \*, and code spans.
function parseMarkerPairs(text: string): MarkerPair[] {
	const processed = text
		.replace(/`[^`\n]+`/g, (m) => " ".repeat(m.length)) // neutralise complete code spans
		.replace(/\\\*/g, "  ");                              // neutralise escaped asterisks

	const stack: MarkerPair[] = [];
	const pairs: MarkerPair[] = [];
	let backtickParity = 0;
	let lineStart = true;

	const re = /[`\n\r]|\*{1,3}/g;
	let m: RegExpExecArray | null;

	while ((m = re.exec(processed)) !== null) {
		const ch = m[0];

		if (ch === "\n" || ch === "\r") { lineStart = true; continue; }
		if (ch === "`")                 { backtickParity ^= 1; lineStart = false; continue; }

		// Asterisk sequence
		const pos = m.index;
		const len = ch.length;
		lineStart = false;

		if (backtickParity) continue; // inside unclosed code span

		// Skip list bullet: single * at start of line followed by a space
		if (len === 1 && lineStart === false) {
			// re-derive: were we at line start before this token?
			const before = processed.slice(0, pos);
			const atLineStart = before === "" || /[\n\r][ \t]*$/.test(before);
			if (atLineStart && processed[pos + 1] === " ") continue;
		}

		const top = stack[stack.length - 1];
		if (top && top.markerLen === len) {
			top.closePos = pos;
			pairs.push({ ...top });
			stack.pop();
		} else {
			stack.push({ openPos: pos, markerLen: len, closePos: null });
		}
	}

	// Unclosed openers have no matching closer
	for (const opener of stack) pairs.push(opener);

	return pairs.sort((a, b) => a.openPos - b.openPos);
}

// O(markers) per tick — find the last opener whose closer hasn't been reached yet.
function getUnclosedMarkerAt(pairs: MarkerPair[], visibleLen: number): MarkerPair | null {
	let result: MarkerPair | null = null;
	for (const p of pairs) {
		if (p.openPos >= visibleLen) break; // sorted; nothing further can qualify
		const closerVisible = p.closePos !== null && p.closePos + p.markerLen <= visibleLen;
		if (!closerVisible) result = p;
	}
	return result;
}

// Per-tick work is O(markers) for the lookup + O(n) for the unavoidable substring copy.
// The O(n) regex parsing that previously ran every tick now runs once via parseMarkerPairs.
function stripIncompleteMarkers(fullText: string, visibleLen: number, pairs: MarkerPair[]): string {
	// O(1): check for a trailing partial marker (e.g. visible ends with * and next char is *)
	let trailingStarLen = 0;
	while (trailingStarLen < 3 && visibleLen - 1 - trailingStarLen >= 0 && fullText[visibleLen - 1 - trailingStarLen] === "*") {
		trailingStarLen++;
	}
	if (trailingStarLen > 0 && trailingStarLen < 3 && visibleLen < fullText.length && fullText[visibleLen] === "*") {
		return fullText.substring(0, visibleLen - trailingStarLen);
	}

	// O(markers): strip unclosed opener, keeping its text content as plain
	const unclosed = getUnclosedMarkerAt(pairs, visibleLen);
	if (unclosed) {
		const visible = fullText.substring(0, visibleLen);
		return visible.slice(0, unclosed.openPos) + visible.slice(unclosed.openPos + unclosed.markerLen);
	}

	return fullText.substring(0, visibleLen);
}

export default function BotMessage({
	message,
	animated,
	onFinished,
	frozen = false,
}: BotMessageProps) {
	const markerPairs = useMemo(() => parseMarkerPairs(message.text), [message.text]);
	const [renderedSoFar, setRenderedSoFar] = useState<number>(0);
	const finishedCalledRef = useRef(false);

	useEffect(() => {
		if (!animated) {
			setRenderedSoFar(message.text.length);
			return;
		}

		if (frozen) {
			setRenderedSoFar(message.text.length);
			return;
		}

		finishedCalledRef.current = false;
		const len = message.text.length;
		const interval = setInterval(() => {
			setRenderedSoFar((prev) => {
				if (prev >= len) {
					clearInterval(interval);
					return prev;
				}
				return prev + 1;
			});
		}, 8);

		return () => clearInterval(interval);
	}, [message.text, animated, frozen]);

	useEffect(() => {
		if (!onFinished) return;
		if (!finishedCalledRef.current && renderedSoFar >= message.text.length) {
			finishedCalledRef.current = true;
			onFinished();
		}
	}, [renderedSoFar, message.text, onFinished]);

	return (
		<div
			style={{
				display: "flex",
				flexDirection: "column",
				alignItems: "flex-start",
			}}
		>
			<div style={{ position: "relative", display: "inline-block" }}>
				<div style={webStyles.botBubble}>
					<ReactMarkdown
						remarkPlugins={[remarkGfm]}
						components={{
							pre: ({ children }) => (
								<pre
									style={{
										whiteSpace: "pre-wrap",
										wordBreak: "break-word",
										overflowX: "auto",
										maxWidth: "100%",
										padding: "8px",
										borderRadius: 6,
										background: "rgba(0,0,0,0.04)",
									}}
								>
									{children}
								</pre>
							),
							code: ({ children }) => (
								<code
									style={{
										whiteSpace: "pre-wrap",
										wordBreak: "break-word",
										overflowWrap: "anywhere",
										maxWidth: "100%",
										display: "inline-block",
									}}
								>
									{children}
								</code>
							),
							li: ({ children }) => (
								<li style={{ lineHeight: "1.6" }}>{children}</li>
							),
							p: ({ children }) => (
								<p style={{ lineHeight: "1.6", margin: "0 0 6px 0" }}>
									{children}
								</p>
							),
							ul: ({ children }) => (
								<ul style={{ paddingLeft: "1.5em", margin: "4px 0", listStyleType: "disc" }}>{children}</ul>
							),
							ol: ({ children }) => (
								<ol style={{ paddingLeft: "1.5em", margin: "4px 0", listStyleType: "decimal" }}>{children}</ol>
							),
							strong: ({ children }) => (
								<strong style={{ fontWeight: "bold", fontFamily: "Aeonik-Bold" }}>{children}</strong>
							),
							a: ({ children, href }) => (
								<a
									href={href}
									target="_blank"
									rel="noopener noreferrer"
									style={webStyles.link}
								>
									{children}
								</a>
							),
						}}
					>
						{stripIncompleteMarkers(message.text, renderedSoFar, markerPairs)}
					</ReactMarkdown>

					{renderedSoFar >= message.text.length && (
						<motion.div
							initial={animated ? { opacity: 0, y: 6 } : undefined}
							animate={{ opacity: 1, y: 0 }}
							transition={{ duration: 1.5 }}
						>
							{message.sources && message.sources.length > 0 && (
								<>
									<div style={webStyles.divider} />
									<h2 style={webStyles.referenceTitle}>References</h2>
									<ol style={webStyles.referenceList}>
										{message.sources.map((s, idx) => (
											<li key={idx} style={webStyles.referenceItem}>
												<a
													href={s.link}
													target="_blank"
													rel="noopener noreferrer"
													style={{ ...webStyles.link, fontWeight: 500 }}
												>
													{s.title || s.link}
												</a>
											</li>
										))}
									</ol>
								</>
							)}
						</motion.div>
					)}
				</div>
			</div>
		</div>
	);
}
