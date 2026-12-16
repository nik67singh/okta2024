from pydantic import BaseModel


class Cookie(BaseModel):
    cookie_name: str
    signed_cookie: str
    path: str
    expires_in: str
    secure: bool
    http_only: bool
    same_site: str


class AuthorizeRequest(BaseModel):
    redirect_uri: str
    scopes: str
    audience: str


class AuthorizeResponse(BaseModel):
    authorize_url: str
    signed_state_cookie: Cookie


class TokenRequest(BaseModel):
    code: str
    state: str


class TokenResponse(BaseModel):
    id_token: str
    ref_id: str
    signed_cookies: list[Cookie]


class ExchangeRequest(BaseModel):
    ref_id: str
    connection: str


class ExchangeResponse(BaseModel):
    access_token: str


class UserInfo(BaseModel):
    sub: str
    email: str
    name: str


class ValidateResponse(BaseModel):
    ref_id: str
