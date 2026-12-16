import os
import base64
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse, unquote
import boto3
from botocore.exceptions import ClientError, NoCredentialsError

from .base_service import BaseService
from ..utils.perf_measure_util import PerformanceMonitor


class ExcelFileRetrievalService(BaseService):
    """
    Service for retrieving and processing Excel and CSV files from S3 when detected in Kendra results.
    """
    
    # Placeholder patterns to skip when validating S3 bucket URL
    PLACEHOLDER_PATTERNS = ['your-bucket', 'your_bucket', 'example-bucket', 'test-bucket']
    
    def __init__(self):
        super().__init__()
        self.s3_client = None
        self.s3_bucket_url = None
        
    def initialize(self, config: Dict[str, Any]) -> None:
        """
        Initialize the Excel file retrieval service.
        
        Args:
            config: Configuration dictionary with boto3_session
        """
        boto3_session = config['boto3_session']
        if boto3_session:
            self.s3_client = boto3_session.client('s3')
        else:
            self.s3_client = boto3.client('s3')
            
        # Get S3 bucket URL from environment
        self.s3_bucket_url = os.environ.get('S3_bucket_url', '')
        self.logger.info(f"ExcelFileRetrievalService initialized with S3 bucket URL: {self.s3_bucket_url}")
    
    def _is_excel_file(self, uri: str) -> bool:
        """
        Check if the document URI points to an Excel or CSV file.
        
        Args:
            uri: Document URI from Kendra
            
        Returns:
            bool: True if the URI points to an Excel or CSV file
        """
        # Decode URL-encoded URI
        decoded_uri = unquote(uri)
        return decoded_uri.lower().endswith(('.xlsx', '.xls', '.csv'))
    
    def _extract_s3_info(self, uri: str) -> Optional[Dict[str, str]]:
        """
        Extract S3 bucket and key from document URI.
        
        Args:
            uri: Document URI from Kendra
            
        Returns:
            Optional[Dict[str, str]]: Dictionary with bucket and key, or None if not S3
        """
        try:
            # Decode URL-encoded URI
            decoded_uri = unquote(uri)
            self.logger.info(f"DEBUG: Parsing S3 URI: {uri} -> decoded: {decoded_uri}")
            self.logger.info(f"DEBUG: S3_bucket_url configured as: '{self.s3_bucket_url}'")
            
            # Check if it's from our S3 bucket (flexible matching)
            # Get current S3_bucket_url from environment (it might have changed since initialization)
            current_s3_bucket_url = os.environ.get('S3_bucket_url', self.s3_bucket_url)
            self.logger.info(f"DEBUG: Current S3_bucket_url from env: '{current_s3_bucket_url}'")
            
            # If we have a configured bucket URL, check for matches (skip placeholder values)
            is_placeholder = any(pattern in current_s3_bucket_url.lower() for pattern in self.PLACEHOLDER_PATTERNS)
            if current_s3_bucket_url and not is_placeholder:
                # Try exact match first
                if current_s3_bucket_url not in decoded_uri:
                    # Try flexible matching - extract bucket name from configuration
                    if current_s3_bucket_url.startswith('http'):
                        # Parse URL format: https://bucket.s3.amazonaws.com
                        parsed_config = urlparse(current_s3_bucket_url)
                        bucket_name = parsed_config.netloc.split('.')[0]
                    else:
                        # Parse simple format: bucket.s3 or just bucket
                        bucket_name = current_s3_bucket_url.split('.')[0]
                    
                    self.logger.info(f"DEBUG: Trying flexible match with bucket name: '{bucket_name}'")
                    if bucket_name not in decoded_uri:
                        self.logger.info(f"DEBUG: Bucket name '{bucket_name}' not found in URI")
                        return None
            else:
                self.logger.info(f"DEBUG: No valid S3 bucket URL configured, processing all S3 URIs")
                
            # Parse S3 URI
            parsed = urlparse(decoded_uri)
            self.logger.info(f"DEBUG: Parsed URI - scheme: {parsed.scheme}, netloc: {parsed.netloc}, path: {parsed.path}")
            
            if parsed.scheme == 's3':
                # s3://bucket/key format
                bucket = parsed.netloc
                key = parsed.path.lstrip('/')
            elif 'amazonaws.com' in parsed.netloc:
                # https://bucket.s3.region.amazonaws.com/key format
                path_parts = parsed.path.strip('/').split('/')
                if len(path_parts) >= 1:
                    # Extract bucket name from hostname (first part before .s3)
                    hostname_parts = parsed.netloc.split('.')
                    if len(hostname_parts) >= 1:
                        bucket = hostname_parts[0]
                        # URL decode the path components
                        key = unquote('/'.join(path_parts))
                    else:
                        return None
                else:
                    return None
            else:
                # Try to extract from the URL structure
                # Assumes format like: https://domain.com/bucket/key
                path_parts = parsed.path.strip('/').split('/')
                if len(path_parts) >= 2:
                    bucket = path_parts[0] 
                    key = '/'.join(path_parts[1:])
                else:
                    return None
            
            result = {'bucket': bucket, 'key': key}
            self.logger.info(f"DEBUG: Successfully extracted S3 info: {result}")
            return result
            
        except Exception as e:
            self.logger.error(f"Error parsing S3 URI '{uri}': {str(e)}")
            return None
    
    @PerformanceMonitor.measure_execution_time("Excel/CSV File Retrieval from S3")
    def _retrieve_excel_from_s3(self, bucket: str, key: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve Excel or CSV file from S3 as binary attachment.
        
        Args:
            bucket: S3 bucket name
            key: S3 object key
            
        Returns:
            Optional[Dict[str, Any]]: Excel/CSV file metadata and binary content, or None if failed
        """
        try:
            self.logger.info(f"Retrieving Excel/CSV file from s3://{bucket}/{key}")
            
            # Download Excel/CSV file from S3
            response = self.s3_client.get_object(Bucket=bucket, Key=key)
            excel_content = response['Body'].read()
            
            # Get file metadata and determine content type based on file extension
            filename = key.split('/')[-1]
            file_ext = filename.lower().split('.')[-1] if '.' in filename else ''
            
            # Determine content type based on file extension
            EXTENSION_TO_MIME_TYPE = {
                'csv': 'text/csv',
                'xls': 'application/vnd.ms-excel',
                'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            }
            default_mime_type = 'application/octet-stream'
            mime_type = EXTENSION_TO_MIME_TYPE.get(file_ext, default_mime_type)
            content_type = response.get('ContentType', mime_type)
            file_size = len(excel_content)
            
            # Encode as base64 for transport
            excel_base64 = base64.b64encode(excel_content).decode('utf-8')
            
            file_attachment = {
                'filename': filename,
                'content_type': content_type,
                'size_bytes': file_size,
                'content_base64': excel_base64,
                's3_uri': f"s3://{bucket}/{key}"
            }
            
            self.logger.info(f"Successfully retrieved Excel/CSV file: {filename} ({file_size} bytes)")
            return file_attachment
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchKey':
                self.logger.error(f"Excel/CSV file not found in S3: s3://{bucket}/{key}")
            elif error_code == 'NoSuchBucket':
                self.logger.error(f"S3 bucket not found: {bucket}")
            else:
                self.logger.error(f"S3 error retrieving Excel/CSV file: {str(e)}")
            return None
            
        except NoCredentialsError:
            self.logger.error("AWS credentials not configured for S3 access")
            return None
            
        except Exception as e:
            self.logger.error(f"Error processing Excel/CSV file s3://{bucket}/{key}: {str(e)}")
            return None
    
    
    def retrieve_excel_files(self, documents: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """
        Process a list of documents and retrieve Excel and CSV files found.
        Optimized to avoid downloading the same S3 file multiple times.
        
        Args:
            documents: List of reranked documents from Kendra
            
        Returns:
            Dict[str, Dict[str, Any]]: Mapping of document URI to Excel/CSV file attachment data
        """
        excel_attachments = {}
        # Cache to avoid downloading same S3 file multiple times
        s3_file_cache = {}
        
        for doc in documents:
            uri = doc.get('uri', '')
            
            if self._is_excel_file(uri):
                self.logger.info(f"Found Excel/CSV file in results: {uri}")
                
                s3_info = self._extract_s3_info(uri)
                if s3_info:
                    s3_key = f"{s3_info['bucket']}/{s3_info['key']}"
                    
                    # Check if we've already downloaded this S3 file
                    if s3_key in s3_file_cache:
                        excel_attachments[uri] = s3_file_cache[s3_key]
                        self.logger.info(f"Using cached Excel/CSV attachment for: {uri}")
                    else:
                        # Download and cache the file
                        excel_attachment = self._retrieve_excel_from_s3(s3_info['bucket'], s3_info['key'])
                        if excel_attachment:
                            s3_file_cache[s3_key] = excel_attachment
                            excel_attachments[uri] = excel_attachment
                            self.logger.info(f"Successfully retrieved and cached Excel/CSV attachment for: {uri}")
                        else:
                            self.logger.warning(f"Failed to retrieve Excel/CSV attachment for: {uri}")
                else:
                    self.logger.warning(f"Could not parse S3 info from URI: {uri}")
        
        self.logger.info(f"Retrieved {len(excel_attachments)} Excel/CSV files from {len(documents)} documents")
        self.logger.info(f"Used {len(s3_file_cache)} unique S3 downloads (avoided {len(excel_attachments) - len(s3_file_cache)} duplicate downloads)")
        return excel_attachments
    
    def enhance_documents_with_excel(self, documents: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Enhance document list by adding Excel and CSV file attachments where applicable.
        
        Args:
            documents: Original reranked documents
            
        Returns:
            Dict[str, Any]: Dictionary containing enhanced documents and Excel/CSV attachments
        """
        if not documents:
            return {'documents': documents, 'excel_attachments': []}
            
        # Retrieve Excel and CSV files
        excel_attachments = self.retrieve_excel_files(documents)
        
        enhanced_documents = []
        # Use a dictionary to deduplicate attachments by S3 URI
        unique_attachments = {}
        
        for doc in documents:
            enhanced_doc = doc.copy()
            uri = doc.get('uri', '')
            
            if uri in excel_attachments:
                excel_attachment = excel_attachments[uri]
                s3_uri = excel_attachment.get('s3_uri', '')
                
                # Add metadata to document indicating it has an Excel/CSV attachment
                enhanced_doc['excel_attachment'] = True
                enhanced_doc['excel_filename'] = excel_attachment['filename']
                enhanced_doc['excel_size_bytes'] = excel_attachment['size_bytes']
                enhanced_doc['excel_s3_uri'] = s3_uri
                
                # Add attachment info to the text for LLM context
                original_text = enhanced_doc.get('text', '')
                file_type = "CSV" if excel_attachment['filename'].lower().endswith('.csv') else "EXCEL"
                attachment_info = f"\n\n[{file_type} FILE ATTACHED: {excel_attachment['filename']} ({excel_attachment['size_bytes']} bytes) - Complete file available for analysis]"
                enhanced_doc['text'] = original_text + attachment_info
                
                # Add to unique attachments dictionary (deduplicates by S3 URI)
                if s3_uri not in unique_attachments:
                    unique_attachments[s3_uri] = excel_attachment
                    self.logger.info(f"Added unique Excel/CSV attachment: {excel_attachment['filename']} from {s3_uri}")
                else:
                    self.logger.info(f"Skipped duplicate Excel/CSV attachment: {excel_attachment['filename']} from {s3_uri}")
            
            enhanced_documents.append(enhanced_doc)
        
        # Convert unique attachments dictionary to list
        attachment_list = list(unique_attachments.values())
        
        self.logger.info(f"Total unique Excel/CSV attachments: {len(attachment_list)}")
        
        return {
            'documents': enhanced_documents,
            'excel_attachments': attachment_list
        }