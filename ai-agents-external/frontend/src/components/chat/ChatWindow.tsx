import React, {
	forwardRef,
	useImperativeHandle,
	useRef,
	useState,
	useEffect,
} from "react";
import ChatPage, { ChatPageHandle } from "./ChatPage";
import ChatHeader from "./ChatHeader";
import TOSPage from "./TOSPage";
import RestrictedAiPage from "./RestrictedAiPage";
import { downloadTranscriptTxt } from "./PDF";
import { getIntroMessage } from "../../util/introMessage";
import { hasTOSAccepted, setTOSAccepted } from "../../util/tosCookie";

type ChatWindowProps = {
	backendEndpoint: string;
	onClose: () => void;
	messages: Message[];
	setMessages: React.Dispatch<React.SetStateAction<Message[]>>;
	conversationId: string | undefined;
	setConversationId: React.Dispatch<React.SetStateAction<string | undefined>>;
	chatStartDate: number;
	setChatStartDate: React.Dispatch<React.SetStateAction<number>>;
	setChatIconText: React.Dispatch<React.SetStateAction<string>>;
	chatOpen: boolean;
	useSSE: boolean;
	restrictiveAiTermsPresent?: boolean;
};

export type ChatWindowHandle = {
	focusInput: () => void;
};

const ChatWindow = forwardRef<ChatWindowHandle, ChatWindowProps>(
	function ChatWindow(props, ref) {
		const pageRef = useRef<ChatPageHandle | null>(null);
		const [tosAccepted, setTosAccepted] = useState(false);
		const [mounted, setMounted] = useState(false);

		useEffect(() => {
			// Defer state updates to avoid hydration mismatch and lint warning
			setTimeout(() => {
				setMounted(true);
				setTosAccepted(hasTOSAccepted());
			}, 0);
		}, []);

		useImperativeHandle(ref, () => ({
			focusInput: () => pageRef.current?.focusInput(),
		}));

		const handleAcceptTOS = () => {
			setTOSAccepted();
			setTosAccepted(true);
		};

		// Show TOS page initially to prevent hydration mismatch
		// Once mounted, show actual state based on cookie
		const showTOS = !mounted || !tosAccepted;

		// moving this from chatpage to chat window, because when we reset chat, we need to renable the text area
		const [disableTextArea, setDisableTextArea] = useState<boolean>(false);

		return (
			<div
				style={{
					maxWidth: 480,
					width: "90vw",
					maxHeight: 670,
					height: "80vh",
					background:
						"radial-gradient(261.51% 147.38% at 120% 170%, rgba(63, 89, 228, 0.60) 28.61%, rgba(63, 89, 228, 0.00) 73.56%), #F1F1F1",
					boxShadow: "0 4px 4.6px 3px rgba(204, 204, 204, 0.26)",
					borderRadius: "12px 12px 0 0",
					overflow: "hidden",
					display: "flex",
					flexDirection: "column",
				}}
			>
				<ChatHeader
					onClose={props.onClose}
					onResetChat={() => {
						props.setMessages([]);
						props.setConversationId(undefined);
						props.setChatStartDate(Date.now());
						setDisableTextArea(false);
					}}
					onRequestTranscriptTxt={() => {
						downloadTranscriptTxt([
							getIntroMessage(props.chatStartDate),
							...props.messages,
						]);
					}}
				/>
				{props.restrictiveAiTermsPresent ? (
					<RestrictedAiPage />
				) : showTOS ? (
					<TOSPage onAccept={handleAcceptTOS} />
				) : (
					<ChatPage
						ref={pageRef}
						messages={props.messages}
						setMessages={props.setMessages}
						conversationId={props.conversationId}
						setConversationId={props.setConversationId}
						chatStartDate={props.chatStartDate}
						backendEndpoint={props.backendEndpoint}
						setChatIconText={props.setChatIconText}
						chatOpen={props.chatOpen}
						useSSE={props.useSSE}
						disableTextArea={disableTextArea}
						setDisableTextArea={setDisableTextArea}
					/>
				)}
			</div>
		);
	},
);

export default ChatWindow;
