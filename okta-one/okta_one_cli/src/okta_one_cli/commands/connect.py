from urllib.parse import urlparse

from okta_one_cli.helpers.config_file import OktaOneConfig
from okta_one_cli.helpers.console import print_error, print_success, print_warning


def _normalize_remote_url(raw_url: str) -> str | None:
    remote_url = raw_url.strip().rstrip("/")
    parsed = urlparse(remote_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return remote_url


def connect_main(args) -> None:
    config = OktaOneConfig()
    cfg = config.load()

    if args.remote:
        remote_url = _normalize_remote_url(args.remote)
        if not remote_url:
            print_error("Invalid remote URL. Please provide a full http:// or https:// API URL.")
            return

        cfg["current_url"] = remote_url
        config.save(cfg)
        print_success(f"Connected to remote environment: {remote_url}")
        return

    # --local (default)
    local_url = cfg.get("local_url")
    if not local_url:
        print_warning("No local URL found. Please run 'okta-one dev launch' first.")
        return

    cfg["current_url"] = local_url
    config.save(cfg)
    print_success(f"Connected to local environment: {local_url}")
