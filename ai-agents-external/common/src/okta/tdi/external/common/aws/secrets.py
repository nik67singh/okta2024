import json
from functools import lru_cache

import botocore.exceptions

from okta.tdi.external.common.aws.client import aws_client
from okta.tdi.external.common.utils import safe_len


@lru_cache(maxsize=1)
def secrets():
    return aws_client("secretsmanager")


def get_secret(secret_arn: str, key: str | None = None) -> str | None:
    """
    Retrieves a secret value from AWS Secrets Manager.

    Args:
        secret_arn: The ARN of the secret to retrieve.
        key: Optional specific key to extract from the secret JSON.
    """
    try:
        res = secrets().get_secret_value(SecretId=secret_arn)
        secret_value = res.get("SecretString")
        if safe_len(secret_value) == 0:
            return None
        if safe_len(key) > 0:
            secret_value = json.loads(secret_value).get(key)
        return secret_value
    except botocore.exceptions.ClientError as e:
        if e.response["Error"]["Code"] == "ResourceNotFoundException":
            return None
        raise


def get_secret_json(secret_arn: str) -> dict | None:
    return json.loads(get_secret(secret_arn))
