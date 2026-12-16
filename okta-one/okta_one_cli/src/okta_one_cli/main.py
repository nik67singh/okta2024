import argparse
from okta_one_cli.helpers.console import print_warning
from okta_one_cli.commands.dev_commands.bootstrap import check_bootstrap_state
from okta_one_cli.commands.connect import connect_main
from okta_one_cli.commands.login import login_main
from okta_one_cli.commands.chat import chat_main
from okta_one_cli.commands.logout import logout_main
from okta_one_cli.commands.connectors import connectors_main
from okta_one_cli.commands.dev_commands.dev import dev_main

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="okta-one",
        description="Okta One CLI — interact with the Okta One agent.",
    )
    subparsers = parser.add_subparsers(dest="command")
    connect_parser = subparsers.add_parser(
        "connect",
        help="Set the active API URL.",
    )
    connect_mode_group = connect_parser.add_mutually_exclusive_group()
    connect_mode_group.add_argument(
        "--local",
        action="store_true",
        default=False,
        help="Connect to the local environment (default).",
    )
    connect_mode_group.add_argument(
        "--remote",
        metavar="URL",
        type=str,
        default=None,
        help="Connect to a remote API server URL instead of the local environment.",
    )
    subparsers.add_parser(
        "login",
        help="Authenticate with Okta to retrieve API credentials for online environment.",
    )
    subparsers.add_parser(
        "logout",
        help="Revoke server-side session and delete local credentials.",
    )
    chat_parser = subparsers.add_parser(
        "chat",
        help="Send a message to the Okta One agent and receive a response."
    )
    chat_parser.add_argument(
        "-m", "--message",
        type=str,
        help="The message to send to the Okta One agent."
    )
    chat_parser.add_argument(
        "-t", "--thread-id",
        type=str,
        help="The thread ID to send the message to."
    )
    chat_parser.add_argument(
        "-d", "--debug",
        action="store_true",
        default=False,
        help="Print the raw JSON response instead of formatted output.",
    )

    connectors_parser = subparsers.add_parser(
        "connectors",
        help="List available connectors.",
    )
    connectors_parser.add_argument(
        "--add",
        metavar="ID",
        default=None,
        help="Connect a connector by ID.",
    )
    dev_parser = subparsers.add_parser(
        "dev",
        help="Developer-only commands.",
    )
    dev_subparsers = dev_parser.add_subparsers(dest="dev_command")
    dev_subparsers.add_parser(
        "bootstrap",
        help="Configure environment variables and store bootstrap state.",
    )
    dev_subparsers.add_parser(
        "status",
        help="Check the local dev environment status.",
    )
    dev_launch_parser = dev_subparsers.add_parser(
        "launch",
        help="Launch the Okta One local dev services.",
    )
    dev_launch_parser.add_argument(
        "target",
        nargs="?",
        choices=("agent", "api", "frontend"),
        default=None,
        help="Optional service to relaunch: agent, api, or frontend.",
    )
    dev_launch_parser.add_argument(
        "--db",
        choices=("local", "online"),
        default="local",
        help="Database mode: local Postgres (default) or online AWS RDS.",
    )
    dev_launch_parser.add_argument(
        "--db-sync",
        action="store_true",
        default=False,
        help="Sync AWS RDS into the local database and exit without launching services.",
    )
    dev_launch_parser.add_argument(
        "--no-terminal-logs",
        action="store_true",
        default=False,
        help="Skip opening new terminal windows for container logs.",
    )
    dev_launch_parser.add_argument(
        "--clean-queue",
        action="store_true",
        default=False,
        help="Cancel all running/pending runs on the local Agent and exit.",
    )
    dev_stop_parser = dev_subparsers.add_parser(
        "stop",
        help="Stop the Okta One agent and API.",
    )
    dev_stop_parser.add_argument(
        "--clean",
        action="store_true",
        default=False,
        help="Also remove dev launch's containers, images, volumes, and stored config.",
    )
    return parser

def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "dev" and args.dev_command in ("bootstrap", "stop"):
        dev_main(args)
        return

    if not check_bootstrap_state():
        print_warning("Environment not bootstrapped. Please run 'okta-one dev bootstrap' first to set up the environment.")
        return

    if args.command == "connect":
        connect_main(args)
    elif args.command == "login":
        login_main(args)
    elif args.command == "logout":
        logout_main(args)
    elif args.command == "chat":
        chat_main(args)
    elif args.command == "connectors":
        connectors_main(args)
    elif args.command == "dev":
        dev_main(args)
    else:
        parser.print_help()
        return

# if __name__ == "__main__":
#     main(["chat", "-m", "Who has access to the Salesforce app?"])