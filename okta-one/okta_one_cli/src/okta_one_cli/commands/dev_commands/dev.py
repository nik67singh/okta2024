from okta_one_cli.commands.dev_commands.status import status_main
from okta_one_cli.commands.dev_commands.launch import launch_main
from okta_one_cli.commands.dev_commands.stop import stop_main
from okta_one_cli.commands.dev_commands.bootstrap import bootstrap_main
from okta_one_cli.helpers.console import console

def dev_main(args):
    if args.dev_command == "status":
        status_main(args)
    elif args.dev_command == "launch":
        launch_main(args)
    elif args.dev_command == "stop":
        stop_main(args)
    elif args.dev_command == "bootstrap":
        bootstrap_main(args)
    else:
        console.print("Usage: okta-one dev <subcommand>")
