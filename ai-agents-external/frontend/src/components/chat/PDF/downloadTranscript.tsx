"use client";
import { pdf } from "@react-pdf/renderer";
import ChatTranscriptPDF from "./ChatTranscriptPDF";
import { Message } from "../../../types/ChatTypes";

export async function downloadTranscript(
	messages: Message[],
	filename?: string,
): Promise<void> {
	if (messages.length === 0) {
		console.warn("No messages to download");
		return;
	}

	try {
		// Generate the PDF blob
		const doc = <ChatTranscriptPDF messages={messages} />;
		const blob = await pdf(doc).toBlob();

		// Create download link
		const url = URL.createObjectURL(blob);
		const link = document.createElement("a");

		// Generate filename with timestamp if not provided
		const now = new Date();
		const timestamp = now.toISOString().split("T")[0]; // YYYY-MM-DD format
		const defaultFilename = `okta-support-transcript-${timestamp}.pdf`;

		link.href = url;
		link.download = filename || defaultFilename;

		// Trigger download
		document.body.appendChild(link);
		link.click();

		// Cleanup
		document.body.removeChild(link);
		URL.revokeObjectURL(url);
	} catch (error) {
		console.error("Failed to generate transcript PDF:", error);
		throw error;
	}
}
