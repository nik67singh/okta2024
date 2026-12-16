from fastapi import Request

from okta.tdi.external.common.utils import safe_len


def user_host(request: Request) -> str:
    xff = request.headers.get("X-Forwarded-For")
    if safe_len(xff) > 0:
        return xff.split(",", 1)[0].strip()
    return request.client.host
