"""
Shared Valkey client construction for SpaceCache / AgentConfigCache /
CollectionResolver / RateLimit.

The initial connect has to survive a cross-VPC TLS handshake to a single
cache.t4g.small node under cold-start load, which can take several seconds.
But valkey-py applies `socket_timeout` (not `socket_connect_timeout`) to that
handshake — see SSLConnection._connect(), which resets the socket to
socket_timeout right after the raw TCP connect and before wrap_socket() does
the handshake. So the cold-start allowance has to live in socket_timeout,
which then also governs every steady-state read/write for the life of the
connection.

connect() gives the handshake the long allowance, then tighten_timeout()
lowers the live socket(s) back down afterward so a Valkey that goes slow or
unresponsive later fails fast instead of stalling the request path for the
full cold-start allowance.
"""
import logging
import os

log = logging.getLogger(__name__)

_COLD_START_TIMEOUT   = 8  # first connect: cross-VPC TLS handshake under load
_STEADY_STATE_TIMEOUT = 2  # applied to the connection once cold start is done


def connect(component: str):
    """Returns a connected, timeout-tightened valkey.Valkey client, or None if
    VALKEY_ENDPOINT is unset or the connection/handshake fails."""
    endpoint = os.environ.get("VALKEY_ENDPOINT")
    if not endpoint:
        log.info(f"{component}: VALKEY_ENDPOINT not set — operating without cache")
        return None
    try:
        import valkey
        tls = os.environ.get("VALKEY_TLS", "false").lower() == "true"
        auth_token = os.environ.get("VALKEY_AUTH_TOKEN") or None
        # VALKEY_ENDPOINT is a bare host, but tolerate a "host:port" value: without
        # this, a port baked into the endpoint would be treated as part of the
        # hostname and glued to VALKEY_PORT again, producing "host:6379:6379" which
        # fails getaddrinfo (Name or service not known) even when the node is up.
        host = endpoint
        port = int(os.environ.get("VALKEY_PORT", "6379"))
        if ":" in host:
            host, _, port_str = host.rpartition(":")
            if port_str.isdigit():
                port = int(port_str)
        kwargs = dict(
            host                   = host,
            port                   = port,
            password               = auth_token,
            decode_responses       = True,
            socket_timeout         = _COLD_START_TIMEOUT,
            socket_connect_timeout = _COLD_START_TIMEOUT,
        )
        if tls:
            kwargs["ssl"] = True
            kwargs["ssl_cert_reqs"] = "none"
        client = valkey.Valkey(**kwargs)
        client.ping()
        _tighten_timeout(client, _STEADY_STATE_TIMEOUT)
        log.info(f"{component}: connected to Valkey at {endpoint} "
                 f"(tls={tls}, auth={'yes' if auth_token else 'no'})")
        return client
    except Exception as e:
        log.warning(f"{component}: Valkey unavailable ({e})")
        return None


def _tighten_timeout(client, timeout: float) -> None:
    """Lower the timeout on the connection(s) just used for the initial ping,
    and on the pool's kwargs so any later reconnect also gets the tighter
    steady-state value (by then the TGW route/ARP path is already warm, so a
    reconnect handshake shouldn't need the full cold-start allowance)."""
    pool = client.connection_pool
    pool.connection_kwargs["socket_timeout"] = timeout
    for conn in list(pool._available_connections) + list(pool._in_use_connections):
        if conn._sock is not None:
            conn._sock.settimeout(timeout)
        conn.socket_timeout = timeout
