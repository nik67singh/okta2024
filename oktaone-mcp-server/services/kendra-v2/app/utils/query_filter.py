"""Query filter utilities for Kendra MCP Server."""

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class QueryFilterBuilder:
    """Build Kendra AttributeFilter for datasource filtering."""
    
    @staticmethod
    def build_datasource_filter(datasource_ids: List[str]) -> Optional[Dict[str, Any]]:
        """
        Build AttributeFilter for datasource IDs.
        
        Returns None if no datasource_ids provided.
        Single datasource uses EqualsTo, multiple use OrAllFilters.
        """
        if not datasource_ids:
            return None
            
        if len(datasource_ids) == 1:
            # Single datasource - simple EqualsTo
            return {
                'EqualsTo': {
                    'Key': '_data_source_id',
                    'Value': {
                        'StringValue': datasource_ids[0]
                    }
                }
            }
        else:
            # Multiple datasources - OR filter
            or_filters = []
            for ds_id in datasource_ids:
                or_filters.append({
                    'EqualsTo': {
                        'Key': '_data_source_id',
                        'Value': {
                            'StringValue': ds_id
                        }
                    }
                })
            return {
                'OrAllFilters': or_filters
            }
