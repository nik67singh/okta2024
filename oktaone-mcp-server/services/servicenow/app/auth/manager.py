import structlog
from app.auth.context import request_auth

logger = structlog.get_logger(__name__)


class AuthManager:

    def get_headers(self) -> dict[str, str]:
        ctx = request_auth.get()
        if not ctx or not ctx.app_token:
            raise ValueError("Missing app_token in request context (X-App-Token header required)")
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {ctx.app_token}",
        }

    # ── Existing token methods ────────────────────────────────────────────

    def _fetch_token(self) -> None:
        if self.config.auth_type == AuthType.CLIENT_CREDENTIALS:
            self._fetch_client_credentials_token()
        else:
            self._fetch_oauth_token()

    def _fetch_client_credentials_token(self) -> None:
        creds: ClientCredentialsConfig = self.config.auth

        try:
            response = requests.post(
                url=creds.token_url,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data={
                    "grant_type": "client_credentials",
                    "client_id": creds.client_id,
                    "client_secret": creds.client_secret,
                },
                timeout=self.config.request_timeout,
            )
        except requests.RequestException as e:
            logger.error("Client credentials token request failed", error=str(e))
            raise ValueError(f"Failed to obtain access token: {e}") from e

        if response.status_code != 200:
            logger.error("Client credentials token request failed", status=response.status_code)
            raise ValueError(
                f"Failed to obtain access token: status {response.status_code}"
            )

        token_data = response.json()
        self._token = token_data["access_token"]
        self._token_type = token_data.get("token_type", "Bearer")
        logger.info("Client credentials token obtained successfully")

    def _fetch_oauth_token(self) -> None:
        oauth: OAuthConfig = self.config.auth

        auth_encoded = base64.b64encode(
            f"{oauth.client_id}:{oauth.client_secret}".encode()
        ).decode()

        try:
            response = requests.post(
                url=oauth.oauth_url,
                headers={
                    "Authorization": f"Basic {auth_encoded}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={
                    "grant_type": "password",
                    "username": oauth.user,
                    "password": oauth.password,
                },
                timeout=self.config.request_timeout,
            )
        except requests.RequestException as e:
            logger.error("OAuth token request failed", error=str(e))
            raise ValueError(f"Failed to obtain OAuth token: {e}") from e

        if response.status_code != 200:
            logger.error("OAuth token request failed", status=response.status_code)
            raise ValueError(
                f"Failed to obtain OAuth token: status {response.status_code}"
            )

        token_data = response.json()
        self._token = token_data["access_token"]
        self._token_type = token_data.get("token_type", "Bearer")
        logger.info("OAuth token obtained successfully")
