"""
Helper utilities for Salesforce MCP server.

Provides filtering and data manipulation helpers.
"""

from typing import Any, Dict, List


def filter_cases(cases: List[Dict[str, Any]], filters: Dict[str, str]) -> List[Dict[str, Any]]:
    """
    Filter cases based on provided criteria.

    Args:
        cases: List of case dicts to filter
        filters: Dict of field_name -> value filters

    Returns:
        Filtered list of cases matching all criteria
    """
    filtered = list(cases)

    for key, value in filters.items():
        if not value:
            continue

        key_upper = key.upper()
        value_upper = value.upper() if isinstance(value, str) else value

        temp_filtered = []
        for case in filtered:
            for case_key, case_value in case.items():
                if case_key.upper() == key_upper:
                    case_value_upper = case_value.upper() if isinstance(case_value, str) else case_value
                    if case_value_upper == value_upper or (isinstance(case_value, str) and value_upper in case_value_upper):
                        temp_filtered.append(case)
                        break

        filtered = temp_filtered

    return filtered
