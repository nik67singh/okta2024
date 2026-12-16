# Identity Gateway (IDGW)

A FastAPI service for identity gateway authentication flows.

## Running Locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The server starts at `http://127.0.0.1:8000`.

## API Documentation

### `POST /api/idgw/authorize`

Initiates an authorization flow and returns an authorization URL with a signed state cookie.

**Request Body:**

| Field          | Type   | Description              |
|----------------|--------|--------------------------|
| `redirect_uri` | string | OAuth redirect URI       |
| `scopes`       | string | Requested scopes         |
| `audience`     | string | Target audience          |
| `prompt`       | string | Auth prompt type         |

**Response Body:**

| Field                 | Type   | Description                  |
|-----------------------|--------|------------------------------|
| `authorize_url`       | string | URL to redirect the user to  |
| `signed_state_cookie` | Cookie | Signed state cookie          |

**Sample Request:**

```json
{
    "redirect_uri": "https://example.com/callback",
    "scopes": "openid profile email",
    "audience": "https://api.example.com",
    "prompt": "login"
}
```

**Sample Response:**

```json
{
    "authorize_url": "https://auth.example.com/authorize?client_id=...",
    "signed_state_cookie": {
        "cookie_name": "session-id",
        "signed_cookie": "eyJhbGciOi...",
        "path": "/",
        "expires_in": "3600",
        "secure": true,
        "http_only": true,
        "same_site": "Lax"
    }
}
```

---

### `POST /api/idgw/token`

Exchanges an authorization callback for tokens and signed cookies.

**Request Body:**

| Field   | Type   | Description                  |
|---------|--------|------------------------------|
| `state` | string | State parameter from callback |

> HTTP request headers are also read from the incoming request.

**Response Body:**

| Field            | Type     | Description                |
|------------------|----------|----------------------------|
| `id_token`       | string   | ID token for the user      |
| `ref_id`         | string   | Reference ID               |
| `signed_cookies` | Cookie[] | List of signed cookies     |

**Sample Request:**

```json
{
    "state": "abc123xyz"
}
```

**Sample Response:**

```json
{
    "id_token": "eyJhbGciOiJSUzI1NiIs...",
    "ref_id": "ref-abc123",
    "signed_cookies": [
        {
            "cookie_name": "session-id",
            "signed_cookie": "eyJhbGciOi...",
            "path": "/",
            "expires_in": "3600",
            "secure": true,
            "http_only": true,
            "same_site": "Lax"
        }
    ]
}
```

---

### `POST /api/idgw/exchange`

Exchanges a reference ID for an access token.

**Request Body:**

| Field        | Type   | Description          |
|--------------|--------|----------------------|
| `ref_id`     | string | Reference ID         |
| `connection` | string | Connection identifier |

**Response Body:**

| Field          | Type   | Description     |
|----------------|--------|-----------------|
| `access_token` | string | Access token    |

**Sample Request:**

```json
{
    "ref_id": "ref-abc123",
    "connection": "google-oauth2"
}
```

**Sample Response:**

```json
{
    "access_token": "eyJhbGciOiJSUzI1NiIs..."
}
```

---

### Cookie Object

| Field           | Type   | Description                              |
|-----------------|--------|------------------------------------------|
| `cookie_name`   | string | Name of the cookie                       |
| `signed_cookie`  | string | Signed cookie value                      |
| `path`          | string | Cookie path                              |
| `expires_in`    | string | Expiration duration                      |
| `secure`        | bool   | Whether the cookie requires HTTPS        |
| `http_only`     | bool   | Whether the cookie is HTTP-only          |
| `same_site`     | string | SameSite attribute (e.g. `Lax`, `Strict`) |

**Example JSON:**

```json
{
    "cookie_name": "session-id",
    "signed_cookie": "eyJhbGciOi...",
    "path": "/",
    "expires_in": "3600",
    "secure": true,
    "http_only": true,
    "same_site": "Lax"
}
```
