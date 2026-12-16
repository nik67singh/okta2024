from jwt import PyJWKClient

from okta.tdi.external.common.env import Env

_jwks_client = None


def get_jwks_client() -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = PyJWKClient(
            f"https://{Env.current().auth_domain}/.well-known/jwks.json"
        )
    return _jwks_client
