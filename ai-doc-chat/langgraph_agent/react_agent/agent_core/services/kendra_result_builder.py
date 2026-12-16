"""Build Kendra results with proper formatting."""
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)


class KendraResultBuilder:
    """Builds Kendra results with necessary fields and S3 document markers."""
    
    @staticmethod
    def build_results(merged_documents: List[Dict]) -> List[Dict]:
        """
        Build Kendra results with necessary fields.
        
        Handles both regular documents and Excel/CSV attachments.
        Marks documents with Excel attachments for S3 access.
        
        Args:
            merged_documents: Documents merged with attachment metadata
            
        Returns:
            List of formatted Kendra results
        """
        kendra_results = []
        
        for doc in merged_documents:
            title = doc.get("title", doc.get("filename", ""))
            uri = doc.get("uri", "")
            
            # Base result structure
            result = {
                "title": title,
                "uri": uri,
                "confidence": doc.get("confidence", "MEDIUM")
            }
            
            # Check if this document has an Excel/CSV attachment or base64 content
            if doc.get("excel_attachment") or doc.get("content_base64"):
                base64_from_doc = doc.get("content_base64", "")
                logger.info(
                    f"Processing Excel doc {title}, "
                    f"content_base64 length: {len(base64_from_doc)}"
                )
                
                result["has_s3_document"] = True
                result["content_base64"] = base64_from_doc
                
                # Use Excel-specific metadata if available
                result["s3_uri"] = doc.get("excel_s3_uri", doc.get("s3_uri", uri))
                result["size_bytes"] = doc.get("excel_size_bytes", doc.get("size_bytes", 0))
                
                # Determine file type
                excel_filename = doc.get("excel_filename", title)
                file_ext = excel_filename.lower().split('.')[-1] if '.' in excel_filename else ''
                result["file_type"] = file_ext
                
                # Use Excel filename if available
                if doc.get("excel_filename"):
                    result["title"] = doc.get("excel_filename")
                
                # Build text annotation for context
                original_text = doc.get("text", "")
                file_type = "CSV" if file_ext == "csv" else "EXCEL"
                
                # Add attachment info to text
                attachment_info = (
                    f"\n\n[{file_type} FILE ATTACHED: {result['s3_uri']} "
                    f"({result['size_bytes']} bytes) - Complete file available for analysis via S3] "
                    f"and file base64 content. {result['content_base64']}."
                )
                result["text"] = (
                    original_text + attachment_info if original_text 
                    else attachment_info.strip()
                )
                
                logger.info(
                    f"Marked document as S3 attachment: {result['title']} "
                    f"({file_ext}, {result['size_bytes']} bytes)"
                )
            else:
                # Regular text document
                result["has_s3_document"] = False
                result["text"] = doc.get("text", "")
            
            kendra_results.append(result)
        
        return kendra_results