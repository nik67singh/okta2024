interface ChatRequest {
	message: string;
	session_id?: string;
	metadata: {
		user_agent: string;
		language: string;
	};
}

interface SourceDoc {
	link: string;
	title: string;
	confidence: string;
	source: string;
}

interface ChatResponseMetadata {
	source_docs?: SourceDoc[];
	identity_ref_id?: string;
}

interface ChatResponse {
    messages: string[];
    session_id: string;
	metadata?: ChatResponseMetadata;
}
