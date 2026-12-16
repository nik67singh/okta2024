from rich.console import Console
from rich.markup import escape

console = Console()


def prompt_text(prompt: str) -> str:
    return console.input(escape(prompt))


def prompt_yes_no(prompt: str, *, default: bool = False) -> bool:
    suffix = "Y/n" if default else "y/N"

    while True:
        reply = prompt_text(f"{prompt} ({suffix}): ").strip().lower()
        if not reply:
            return default
        if reply in {"y", "yes"}:
            return True
        if reply in {"n", "no"}:
            return False
        print_warning("Please enter 'y' or 'n'.")


def print_error(msg: str) -> None:
    console.print(f"[red]{escape(msg)}[/red]")


def print_warning(msg: str) -> None:
    console.print(f"[yellow]{escape(msg)}[/yellow]")


def print_success(msg: str) -> None:
    console.print(f"[green]{escape(msg)}[/green]")


def print_info(msg: str) -> None:
    console.print(escape(msg))


def print_dim(msg: str) -> None:
    console.print(f"[dim]{escape(msg)}[/dim]")
