"""
Post-Processing Node for Agent Output.

This module contains a single node that handles all post-processing:
1. Apply Bedrock guardrails to the answer
2. Format the final response
3. Generate and store feedback ID

This consolidated approach minimizes latency overhead from multiple node transitions.
"""
import logging
import uuid

from ...graph.AgentStateCustom import AgentStateCustom
from ...services.guardrail_service import GuardrailService
from ...services.feedback_service import FeedbackService
from ...utils.document_utils import DocumentLinkConverter

logger = logging.getLogger(__name__)


class PostProcessingNode:
    """
    Single node for all post-processing operations.

    Combines guardrails, response formatting, and feedback tracking
    to minimize node transition overhead.
    """

    def __init__(
        self,
        guardrail_service: GuardrailService,
        feedback_service: FeedbackService
    ):
        """
        Initialize post-processing node.

        Args:
            guardrail_service: GuardrailService instance
            feedback_service: FeedbackService instance
        """
        self.guardrail_service = guardrail_service
        self.feedback_service = feedback_service

    async def __call__(
        self,
        state: AgentStateCustom,
        config: dict = None
    ) -> AgentStateCustom:
        """
        Execute all post-processing steps.

        Extracts metadata and answer from messages, applies guardrails,
        and generates feedback_id if query_id is present in tool response.

        Args:
            state: Current agent state with messages
            config: Optional runtime config

        Returns:
            Updated state with answer, metadata, and feedback_id
        """
        logger.info("=== Post-Processing Node ===")

        # Step 1: Get metadata from state (populated by InitializeNode)
        logger.info("Step 1: Getting metadata from state...")
        source_docs = state.get("source_docs", [])
        confidence_score = state.get("confidence_score")
        
        # Generate query_id if not present
        query_id = state.get("query_id")
        if not query_id:
            query_id = str(uuid.uuid4())
            logger.info(f"Generated query_id: {query_id}")
        else:
            logger.info(f"Using existing query_id: {query_id}")

        # Step 2: Extract final answer from last AIMessage
        logger.info("Step 2: Extracting final answer from messages...")
        answer = self._extract_final_answer(state)

        # Step 3: Apply Guardrails (async)
        logger.info("Step 3: Applying guardrails to answer...")
        if answer:
            guarded_answer = await self.guardrail_service.apply_guardrail_policy(
                answer, content_type="output"
            )
            logger.info(f"Guardrails applied - original: {len(answer)}, guarded: {len(guarded_answer)}")
        else:
            logger.warning("No answer extracted from messages")
            guarded_answer = ""

        logger.info(f"Response - length: {len(guarded_answer)} chars, "
                   f"source_docs: {len(source_docs)}, confidence: {confidence_score}")

        result_id = str(uuid.uuid4())

        feedback_id = await self.feedback_service.store_feedback_id(
            query_id=query_id,
            result_id=result_id
        )

        logger.info(f"Feedback ID generated: {feedback_id}")

        # Update state with all results
        result = {
            **state,
            "answer": guarded_answer,
            "source_docs": source_docs,
            "confidence_score": confidence_score,
            "query_id": query_id,
            "feedback_id": feedback_id,
        }

        logger.info("Post-processing completed")
        return result

    async def _extract_metadata_from_messages(self, state):
        """
        Extract source_docs, confidence_score, and query_id from ToolMessages.

        Converts S3 URIs to Google Drive links and handles Salesforce case URIs.
        """
        try:
            from langchain_core.messages import ToolMessage
            import json

            all_source_docs = []
            confidence_scores = []
            query_id = None

            # Extract from ToolMessages
            for msg in state.get("messages", []):
                if isinstance(msg, ToolMessage):
                    tool_name = getattr(msg, 'name', '')

                    # Check if this is a Kendra tool
                    if 'kendra' in tool_name.lower():
                        try:
                            data = json.loads(msg.content)

                            # Extract source docs
                            if "results" in data:
                                for doc in data["results"]:
                                    uri = doc.get("uri", "")
                                    title = doc.get("title", "")

                                    # Convert URI to appropriate link using utility (async)
                                    converted_link = await DocumentLinkConverter.convert_uri_to_link(uri, title)

                                    all_source_docs.append({
                                        "link": converted_link,
                                        "title": title,
                                        "confidence": doc.get("confidence", "MEDIUM")
                                    })

                            # Extract confidence score
                            if "confidence_score" in data:
                                confidence_scores.append(data["confidence_score"])

                            # Extract query_id if present
                            if "query_id" in data:
                                query_id = data["query_id"]
                                logger.info(f"Extracted query_id: {query_id}")

                        except Exception as e:
                            logger.warning(f"Failed to parse tool message: {e}")

            # Auto-generate query_id if not present
            if not query_id:
                query_id = str(uuid.uuid4())
                logger.info(f"Auto-generated query_id: {query_id}")

            # Deduplicate source docs by link, keeping highest confidence
            deduplicated_docs = self._deduplicate_source_docs(all_source_docs)
            logger.info(f"Deduplicated source docs: {len(all_source_docs)} -> {len(deduplicated_docs)}")

            avg_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else None
            return deduplicated_docs[:5], avg_confidence, query_id

        except Exception as e:
            logger.error(f"Error extracting metadata: {e}")
            # Auto-generate query_id even on error
            fallback_query_id = str(uuid.uuid4())
            logger.info(f"Auto-generated fallback query_id: {fallback_query_id}")
            return [], None, fallback_query_id

    def _deduplicate_source_docs(self, source_docs):
        """
        Deduplicate source documents by link.

        When duplicates are found, keeps the one with highest confidence.
        Confidence priority: HIGH > VERY_HIGH > MEDIUM > LOW

        Args:
            source_docs: List of source doc dictionaries with 'link', 'title', 'confidence'

        Returns:
            List of deduplicated source docs
        """
        confidence_priority = {
            "VERY_HIGH": 4,
            "HIGH": 3,
            "MEDIUM": 2,
            "LOW": 1
        }

        seen_links = {}

        for doc in source_docs:
            link = doc.get("link", "")
            if not link:
                continue

            # If we've seen this link before, keep the one with higher confidence
            if link in seen_links:
                existing_conf = confidence_priority.get(
                    seen_links[link].get("confidence", "MEDIUM"), 2
                )
                new_conf = confidence_priority.get(doc.get("confidence", "MEDIUM"), 2)

                if new_conf > existing_conf:
                    seen_links[link] = doc
            else:
                seen_links[link] = doc

        return list(seen_links.values())

    def _extract_final_answer(self, state):
        """Extract final answer from last AIMessage without tool_calls."""
        try:
            from langchain_core.messages import AIMessage

            messages = state.get("messages", [])
            for msg in reversed(messages):
                if isinstance(msg, AIMessage):
                    # Skip messages with tool_calls - those are intermediate
                    if hasattr(msg, 'tool_calls') and msg.tool_calls:
                        continue

                    # Extract content
                    if isinstance(msg.content, str):
                        return msg.content
                    elif isinstance(msg.content, list):
                        # Handle structured content
                        text_parts = []
                        for part in msg.content:
                            if isinstance(part, dict) and part.get("type") == "text":
                                text_parts.append(part.get("text", ""))
                            elif isinstance(part, str):
                                text_parts.append(part)
                        return " ".join(text_parts)
                    else:
                        return str(msg.content)

            return ""

        except Exception as e:
            logger.error(f"Error extracting final answer: {e}")
            return ""
