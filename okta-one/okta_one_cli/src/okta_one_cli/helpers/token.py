import keyring

_SERVICE = "okta-one-cli"
_KEY = "access_token"


def save_access_token(access_token: str) -> None:
    keyring.set_password(_SERVICE, _KEY, access_token)


def load_access_token() -> str | None:
    return keyring.get_password(_SERVICE, _KEY)


def delete_access_token() -> None:
    keyring.delete_password(_SERVICE, _KEY)
