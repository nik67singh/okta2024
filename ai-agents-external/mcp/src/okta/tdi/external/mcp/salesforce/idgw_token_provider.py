from typing import Optional, Tuple

from okta.tdi.external.common.cache.client import cache_get, cache_set
from okta.tdi.external.common.http import fetch_json
from okta.tdi.external.common.utils import logger

log = logger(__name__)

_DEFAULT_USER_ID_TTL = 3600  # 1 hour — user_id is immutable per ref_id


class IdgwTokenProvider:
    def __init__(
        self,
        idgw_base_url: str,
        sf_instance_url: str,
        connection: str,
    ):
        self._idgw_base_url = idgw_base_url.rstrip("/")
        self._sf_instance_url = sf_instance_url.rstrip("/")
        self._connection = connection

    async def get_credentials(self, ref_id: str) -> Tuple[Optional[str], Optional[str]]:
        token = await self._exchange(ref_id)
        if not token:
            return None, None

        cached_user_id = await cache_get(ref_id)
        if cached_user_id:
            return token, cached_user_id

        user_id = await self._resolve_user_id(token)
        if not user_id:
            return None, None

        await cache_set(ref_id, user_id, ttl=_DEFAULT_USER_ID_TTL)
        return token, user_id

    async def _exchange(self, ref_id: str) -> Optional[str]:
        """Call IDGW POST /v1/exchange to obtain a federated SF token."""
        url = f"{self._idgw_base_url}/v1/exchange"
        payload = {"ref_id": ref_id, "connection": self._connection}

        try:
            data = await fetch_json(url=url, payload=payload, timeout=10)
            access_token = data.get("access_token")
            if access_token:
                log.info(f"IDGW token exchange succeeded  ref_id={ref_id}")
                return access_token
            log.warning(f"IDGW exchange returned no access_token  ref_id={ref_id}")
            return None
        except Exception:
            log.exception(f"IDGW exchange failed  ref_id={ref_id}")
            return None

    async def _resolve_user_id(self, sf_token: str) -> Optional[str]:
        """Call Salesforce /services/oauth2/userinfo to get the user_id."""
        url = f"{self._sf_instance_url}/services/oauth2/userinfo"
        try:
            data = await fetch_json(
                url=url,
                method="GET",
                headers={"Authorization": f"Bearer {sf_token}"},
                timeout=10,
            )
            user_id = data.get("user_id")
            if user_id:
                log.info("Resolved SF user_id from userinfo")
                return user_id
            log.warning("Userinfo returned no user_id")
            return None
        except Exception:
            log.exception("Salesforce userinfo call failed")
            return None

