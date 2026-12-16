from functools import lru_cache

from okta.tdi.external.common.aws.client import aws_client
from okta.tdi.external.common.env import Env


@lru_cache(maxsize=1)
def rds():
    return aws_client("rds", region_name=Env.current().aws_region)


def generate_db_token(host: str, port: int, db_user: str) -> str:
    return rds().generate_db_auth_token(DBHostname=host, Port=port, DBUsername=db_user)
