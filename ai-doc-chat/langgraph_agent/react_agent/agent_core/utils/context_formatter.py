"""Format retrieval results for LLM context injection."""
import logging
from typing import Dict, List

logger = logging.getLogger(__name__)


class ContextFormatter:
    """Formats Kendra and Web Search results into LLM-consumable context."""
    
    def format_context(
        self,
        kendra_results: List[Dict],
        web_results: List[Dict]
    ) -> str:
        """
        Format retrieved documents into context string for prompt injection.
        
        Excludes base64 content to avoid token limits.
        Excel/CSV files are referenced via S3 URIs for direct model access.
        """
        if not kendra_results and not web_results:
            return ""

        context_parts = []
        
        # Separate S3 documents (Excel/CSV) from text results
        s3_documents = [doc for doc in kendra_results if doc.get("has_s3_document")]
        text_results = [doc for doc in kendra_results if not doc.get("has_s3_document")]
        
        # Format S3 documents section
        if s3_documents:
            context_parts.extend(self._format_s3_documents(s3_documents))
        
        # Format text-based results
        if text_results or web_results:
            context_parts.append("RELEVANT DOCUMENTATION CONTEXT")
            context_parts.append("=" * 80)
            context_parts.append("")
        
        # Add Kendra text results
        if text_results:
            context_parts.extend(self._format_kendra_text_results(text_results))

        # Add Web results
        if web_results:
            context_parts.extend(self._format_web_results(web_results))

        return "\n".join(context_parts)
    
    def _format_s3_documents(self, s3_documents: List[Dict]) -> List[str]:
        """Format S3 Excel/CSV documents section."""
        parts = []
        parts.append("=" * 80)
        parts.append("EXCEL/CSV FILES AVAILABLE FOR ANALYSIS")
        parts.append("=" * 80)
        parts.append("\nThe following Excel/CSV files are available for complete analysis:\n")
        
        for i, doc in enumerate(s3_documents, 1):
            filename = doc.get("title", "Unknown file")
            size_bytes = doc.get("size_bytes", 0)
            size_mb = round(size_bytes / (1024 * 1024), 2) if size_bytes > 0 else 0
            s3_uri = doc.get("s3_uri", "")
            file_type = doc.get("file_type", "unknown").upper()
            
            parts.append(f"\n{i}. **{filename}**")
            parts.append(f"   - Type: {file_type} file")
            parts.append(f"   - Size: {size_mb} MB ({size_bytes:,} bytes)")
            parts.append(f"   - Location: {s3_uri}")
            parts.append(f"   - Status: ✓ Complete file available via S3")
        
        parts.append("\n⚠️  IMPORTANT: You have direct access to the COMPLETE Excel/CSV files above.")
        parts.append("When answering questions about data in these files:")
        parts.append("  • Access and analyze ALL sheets, formulas, charts, and formatting")
        parts.append("  • Provide comprehensive analysis based on the FULL file contents")
        parts.append("  • Perform calculations, aggregations, and data transformations as needed")
        parts.append("  • Reference specific cells, ranges, or sheets when relevant")
        parts.append("  • Do NOT rely on document chunks - use the complete file data\n")
        parts.append("=" * 80)
        parts.append("")
        
        return parts
    
    def _format_kendra_text_results(self, text_results: List[Dict]) -> List[str]:
        """Format Kendra text results."""
        parts = []
        
        for doc in text_results:
            title = doc.get("title", "Untitled")
            url = doc.get("uri", "")
            content = doc.get("text", "")
            
            # Truncate very long content
            max_chars = 100000  # Approx. 15,000 tokens
            if len(content) > max_chars:
                content = content[:max_chars] + "... [Content truncated]"
            
            parts.append(f"**{title}** ({url})")
            parts.append(f"{content}\n")
        
        return parts
    
    def _format_web_results(self, web_results: List[Dict]) -> List[str]:
        """Format web search results."""
        parts = []
        
        for doc in web_results:
            title = doc.get("title", "Untitled")
            url = doc.get("url", "")
            content = doc.get("snippet", "")
            
            parts.append(f"**{title}** ({url})")
            parts.append(f"{content}\n")
        
        return parts