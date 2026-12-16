interface SSERequest {
	message: string;
	session_id?: string;
	metadata: {
		user_agent: string;
		language: string;
	};
}

interface SSEBatchEvent {
	messages: string[];
	session_id: string;
	metadata?: ChatResponseMetadata;
}

interface SSEDoneEvent {}
