from functools import lru_cache

from okta.tdi.external.common.aws.client import aws_client


@lru_cache(maxsize=1)
def ssm():
    return aws_client("ssm")


def ssm_iterator(prefix: str, is_recursive: bool = False):
    """
    Iterate over SSM parameters with the given prefix.
    Args:
        prefix: The prefix to filter parameters by.
        is_recursive: Whether to include parameters in sub-paths of the prefix.
    Yields:
        Tuples of (parameter name without prefix, parameter value).
    """
    prefix_len = len(prefix) + int(not prefix.endswith("/"))
    paginator = ssm().get_paginator("get_parameters_by_path")
    for page in paginator.paginate(Path=prefix, Recursive=is_recursive):
        for param in page.get("Parameters", []):
            yield param["Name"][prefix_len:], param["Value"]
