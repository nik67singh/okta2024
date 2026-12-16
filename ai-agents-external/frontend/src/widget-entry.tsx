console.log("Widget entry loaded");

import { createRoot } from "react-dom/client";
import Widget from "./components/chat/ChatWidget";

import globalStyles from "./index.css?inline";

declare global {
	interface Window {
		chatWidgetConfig: {
			backendEndpoint: string;
			useSSE: boolean;
			authRedirect?: () => void;
			sfUserId?: string;
			restrictiveAiTermsPresent?: boolean;
		};
	}
}

const getGlobalConfig = () => {
	return typeof window !== "undefined" && window.chatWidgetConfig
		? window.chatWidgetConfig
		: null;
};

const ensureContainer = (): HTMLElement => {
	let container = document.getElementById("chat-widget-container");
	if (!container) {
		container = document.createElement("div");
		container.id = "chat-widget-container";
		document.body.appendChild(container);
	}
	return container;
};

const mountWidget = (containerEl: HTMLElement) => {
	const style = document.createElement("style");
	document.head.appendChild(style);

	// Ensure the host page has the desired viewport meta (create or update)
	const _viewport = document.head.querySelector('meta[name="viewport"]');
	const _viewportContent =
		"width=device-width, initial-scale=1, maximum-scale=1, user-scalable=0";
	if (_viewport) {
		_viewport.setAttribute("content", _viewportContent);
	} else {
		const meta = document.createElement("meta");
		meta.name = "viewport";
		meta.content = _viewportContent;
		document.head.appendChild(meta);
	}

	// 1. Create the Shadow Root
	const shadow = containerEl.attachShadow({ mode: "open" });

	// 2. Create a hidden div inside the shadow for React to mount into
	const reactRoot = document.createElement("div");
	// Expose a predictable id for the widget root inside the shadow DOM
	reactRoot.id = "chat-widget-root";

	// 3. Create a style tag and put your global CSS inside it
	const styleTag = document.createElement("style");
	styleTag.textContent = globalStyles;

	// 4. Attach both to the shadow root
	shadow.appendChild(styleTag);
	shadow.appendChild(reactRoot);

	const globalConfig = getGlobalConfig();

	console.log("Global Config:", globalConfig);
	const backendEndpoint = globalConfig?.backendEndpoint || "";
	const useSSE = globalConfig?.useSSE === true;
	const authRedirect = globalConfig?.authRedirect;
	const sfUserId = globalConfig?.sfUserId;
	const restrictiveAiTermsPresent = globalConfig?.restrictiveAiTermsPresent === true;

	// 5. Render React into the element INSIDE the shadow root
	const root = createRoot(reactRoot);
	root.render(<Widget backendEndpoint={backendEndpoint} useSSE={useSSE} authRedirect={authRedirect} sfUserId={sfUserId} restrictiveAiTermsPresent={restrictiveAiTermsPresent} />);
};

// Wait until DOM is ready so we can safely append to body when needed
if (document.readyState === "loading") {
	document.addEventListener("DOMContentLoaded", () => {
		const container = ensureContainer();
		mountWidget(container);
	});
} else {
	const container = ensureContainer();
	mountWidget(container);
}
