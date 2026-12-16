import os
import time
from functools import lru_cache

import boto3
from botocore.credentials import RefreshableCredentials
from botocore.session import get_session

from okta.tdi.external.common.http import awaited_fetch_json
from okta.tdi.external.common.utils import logger

log = logger(__name__)

# Basic AWS SDK config and setup routines


def refresh_credentials(server):
    """
    See example in boto3_session
    """
    content = awaited_fetch_json(url=server, timeout=10)
    log.info("Refreshed AWS credentials")
    return {
        "token": content["Token"],
        "expiry_time": content["Expiration"],
        "access_key": content["AccessKeyId"],
        "secret_key": content["SecretAccessKey"],
    }


@lru_cache(maxsize=1)
def boto3_session():
    """
    There is always one boto3 session per process.
    """
    profile = os.getenv("AWS_CREDENTIALS_PROFILE")
    if profile is not None:
        log.info(f"Authenticating with credentials profile {profile}")
        return boto3.Session(profile_name=profile)
    server = os.getenv("AWS_CREDENTIALS_SERVER")
    if server is not None:
        log.info(f"Authenticating with credentials server {server}")
        botocore_session = get_session()
        botocore_session._credentials = RefreshableCredentials.create_from_metadata(
            metadata=refresh_credentials(server),
            refresh_using=lambda: refresh_credentials(server),
            method="server_credentials",
        )
        return boto3.Session(botocore_session=botocore_session)
    log.info("Authenticating with default credentials")
    return boto3.Session()


def assumed_credentials(assumed_roles: str | list[str]):
    """
    In some situations (e.g. DataCatalog -> External Account Redshift) it is necessary
    to have a chain of assumed roles to get to the final credentials.
    """
    credentials = {}
    for role in [assumed_roles] if isinstance(assumed_roles, str) else assumed_roles:
        sts = boto3_session().client("sts") if len(credentials) == 0 else boto3.Session().client(
            "sts",
            aws_access_key_id=credentials["access_key"],
            aws_secret_access_key=credentials["secret_key"],
            aws_session_token=credentials["token"],
        )
        next_credentials = sts.assume_role(RoleArn=role, RoleSessionName=f"session_{time.time_ns()}")["Credentials"]
        log.info(f"Assuming role {role}")
        credentials["access_key"] = next_credentials["AccessKeyId"]
        credentials["secret_key"] = next_credentials["SecretAccessKey"]
        credentials["token"] = next_credentials["SessionToken"]
        credentials["expiry_time"] = next_credentials["Expiration"]
    return credentials


def aws_client(name: str, assumed_roles: str | tuple[str, ...] | None = None, **kwargs):
    """
    Get a boto3 client for the specified service, optionally assuming a chain of roles first.
    Note: kwargs are passed directly to the boto3 client constructor, allowing for customization such as region_name.
    Note: tuple is hashable and can be used for caching, while list is more convenient for callers, so both are supported for assumed_roles.
    """
    if assumed_roles is None:
        return boto3_session().client(name, **kwargs)
    credentials = assumed_credentials(assumed_roles)
    return boto3.Session().client(
        name,
        aws_access_key_id=credentials["access_key"],
        aws_secret_access_key=credentials["secret_key"],
        aws_session_token=credentials["token"],
        **kwargs
    )
