import readline  # noqa: F401  # enables arrow-key/line editing for console.input()
import os
from pathlib import Path
from okta_one_cli.helpers.config_file import OktaOneConfig
from okta_one_cli.helpers.console import console, print_info, print_success, print_warning, prompt_text, prompt_yes_no

# Default locations of each service's .env file, relative to the repo root.
DEFAULT_AGENT_ENV = "backend/agent/.env"
DEFAULT_API_ENV = "api/.env"


def _repo_root() -> Path:
    # bootstrap.py lives at <repo>/okta_one_cli/src/okta_one_cli/commands/dev_commands/bootstrap.py — root is 5 levels up
    return Path(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..")))


def check_bootstrap_state() -> bool:
    return OktaOneConfig().is_bootstrapped()


def _prompt_path(label: str, default: Path) -> Path:
    """Prompt for a .env path, showing the default and whether it currently exists."""
    hint = "found" if default.is_file() else "not found"
    user_input = prompt_text(f"  {label} .env path (Enter for {default}; currently {hint}): ").strip()
    return Path(user_input).expanduser() if user_input else default


def bootstrap_main(args):
    config = OktaOneConfig()

    if config.is_bootstrapped():
        print_warning("You are already bootstrapped. Proceeding will override your stored configuration.")
        try:
            if not prompt_yes_no("Continue", default=False):
                print_info("Bootstrap cancelled.")
                return
        except (EOFError, KeyboardInterrupt):
            print_info("\nBootstrap cancelled.")
            return

    root = _repo_root()
    agent_default = config.get_agent_env_path() or root / DEFAULT_AGENT_ENV
    api_default = config.get_api_env_path() or root / DEFAULT_API_ENV

    console.print("=" * 60)
    console.print("Okta One — Environment Configuration")
    console.print("=" * 60)
    console.print("Point the CLI at each service's .env file.")
    console.print("Press Enter to accept the shown path, or type a new one.\n")

    try:
        agent_path = _prompt_path("Agent", agent_default)
        api_path = _prompt_path("API", api_default)
    except (EOFError, KeyboardInterrupt):
        print_info("\nBootstrap cancelled.")
        return

    for label, path in (("Agent", agent_path), ("API", api_path)):
        if not path.is_file():
            print_warning(f"Warning: {label} .env not found at {path}. Saving the path anyway.")

    config.set_bootstrap(str(agent_path), str(api_path))

    console.print()
    print_success(f"Bootstrap complete. Configuration saved to {config.path}")
