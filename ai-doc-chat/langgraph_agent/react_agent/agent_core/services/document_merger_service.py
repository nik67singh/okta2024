"""Merge Kendra documents with Excel/CSV attachments."""
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)


class DocumentMergerService:
    """Merges Kendra documents with their Excel/CSV attachments."""
    
    @staticmethod
    def merge_documents_with_attachments(
        documents: List[Dict],
        excel_attachments: List[Dict]
    ) -> List[Dict]:
        """
        Merge Kendra documents with their Excel/CSV attachments.
        
        Matches documents to attachments by filename, enriching documents with
        Excel metadata and marking them for S3 access.
        
        Only includes ONE Excel/CSV file with the highest relevance score > 0.75.
        Documents are already sorted by relevance, so we pick the first match.
        
        Args:
            documents: List of Kendra document results (sorted by relevance)
            excel_attachments: List of Excel/CSV attachment metadata
            
        Returns:
            List of merged Kendra results with Excel attachment info
        """
        # Build a lookup map of attachments by filename
        attachment_map = {}
        for attachment in excel_attachments:
            filename = attachment.get('filename', '').strip()
            if filename:
                attachment_map[filename] = attachment
        
        logger.info(f"Built attachment map with {len(attachment_map)} Excel/CSV files")
        
        merged_results = []
        s3_document_added = False
        seen_filenames = set()
        
        # Process each document
        for doc in documents:
            doc_title = doc.get('title', '').strip()
            
            # Check if this document has a matching Excel attachment
            if doc_title in attachment_map and not s3_document_added:
                attachment = attachment_map[doc_title]
                
                # Skip duplicates
                if doc_title in seen_filenames:
                    logger.info(f"Skipping duplicate attachment: {doc_title}")
                    continue
                
                # Check relevance score (must be > 0.75)
                relevance_score = doc.get('relevance_score', 0.0)
                logger.info(
                    f"Checking attachment for document: {doc_title}, "
                    f"relevance score: {relevance_score:.3f}"
                )
                
                if relevance_score > 0.75:
                    s3_document_added = True
                    seen_filenames.add(doc_title)
                    
                    # Merge document with attachment metadata
                    merged_doc = doc.copy()
                    merged_doc['excel_attachment'] = True
                    merged_doc['excel_filename'] = attachment.get('filename', '')
                    merged_doc['excel_size_bytes'] = attachment.get('size_bytes', 0)
                    merged_doc['s3_uri'] = attachment.get('s3_uri', '')
                    base64_content = attachment.get('content_base64', '')
                    merged_doc['content_base64'] = base64_content
                    
                    logger.info(
                        f"Added Excel attachment with relevance score {relevance_score:.3f}: "
                        f"{merged_doc['excel_filename']} ({merged_doc['excel_size_bytes']} bytes), "
                        f"content_base64 length: {len(base64_content)}"
                    )
                    
                    merged_results.append(merged_doc)
                else:
                    # Low relevance - add as regular document
                    logger.info(
                        f"Skipping Excel attachment with low relevance score {relevance_score:.3f} "
                        f"(threshold: 0.75): {attachment.get('filename')}"
                    )
                    merged_results.append(doc)
            else:
                # Regular document without attachment OR already added an S3 document
                if doc_title in attachment_map and s3_document_added:
                    logger.info(
                        f"Skipping additional Excel attachment (limit: 1): "
                        f"{attachment_map[doc_title].get('filename')}"
                    )
                merged_results.append(doc)
        
        # Log unmatched attachments
        matched_filenames = seen_filenames
        unmatched_count = len([
            filename for filename in attachment_map.keys() 
            if filename not in matched_filenames
        ])
        if unmatched_count > 0:
            logger.info(
                f"Skipped {unmatched_count} standalone Excel files "
                f"(no matching Kendra document)"
            )
        
        logger.info(
            f"Final merged results: {len(merged_results)} documents "
            f"(S3 document added: {s3_document_added})"
        )
        
        return merged_results