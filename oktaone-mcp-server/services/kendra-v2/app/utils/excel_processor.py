"""Excel file processing utilities for Kendra MCP Server."""

import base64
import logging
from typing import Any, Dict, Optional
from urllib.parse import urlparse, unquote

logger = logging.getLogger(__name__)


class ExcelProcessor:
    """Utility class for handling Excel and CSV files."""

    EXCEL_EXTENSIONS = ('.xlsx', '.xls', '.csv')
    
    EXTENSION_TO_MIME_TYPE = {
        'csv': 'text/csv',
        'xls': 'application/vnd.ms-excel',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    }

    @staticmethod
    def is_excel_file(uri: str) -> bool:
        """Check if URI points to Excel/CSV file."""
        decoded_uri = unquote(uri)
        return decoded_uri.lower().endswith(ExcelProcessor.EXCEL_EXTENSIONS)

    @staticmethod
    def extract_s3_info(uri: str) -> Optional[Dict[str, str]]:
        """Extract S3 bucket and key from URI."""
        try:
            decoded_uri = unquote(uri)
            parsed = urlparse(decoded_uri)

            if parsed.scheme == 's3':
                bucket = parsed.netloc
                key = parsed.path.lstrip('/')
            elif 'amazonaws.com' in parsed.netloc:
                hostname_parts = parsed.netloc.split('.')
                if len(hostname_parts) >= 1:
                    bucket = hostname_parts[0]
                    path_parts = parsed.path.strip('/').split('/')
                    key = unquote('/'.join(path_parts))
                else:
                    return None
            else:
                return None

            return {'bucket': bucket, 'key': key}
        except Exception as e:
            logger.debug(f"Failed to extract S3 info from URI {uri}: {e}")
            return None

    @staticmethod
    def format_excel_response(
        excel_content: bytes, 
        filename: str
    ) -> Dict[str, Any]:
        """Format Excel file data for response."""
        file_ext = filename.lower().split('.')[-1] if '.' in filename else ''
        content_type = ExcelProcessor.EXTENSION_TO_MIME_TYPE.get(
            file_ext, 
            'application/octet-stream'
        )
        excel_base64 = base64.b64encode(excel_content).decode('utf-8')

        return {
            'filename': filename,
            'content_type': content_type,
            'size_bytes': len(excel_content),
            'content_base64': excel_base64
        }
