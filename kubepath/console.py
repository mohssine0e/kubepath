"""Rich console singleton for kubepath."""

from rich.console import Console
from rich.theme import Theme

# Custom theme for kubepath
KUBEPATH_THEME = Theme({
    "info": "cyan",
    "warning": "yellow",
    "error": "bold red",
    "success": "bold green",
    "hint": "dim italic",
    "chapter": "bold magenta",
    "points": "bold yellow",
    "progress.complete": "cyan",
    "progress.remaining": "dim",
})

# Singleton console instance
_console: Console | None = None


def get_console() -> Console:
    """Get the singleton Rich console instance."""
    global _console
    if _console is None:
        _console = Console(theme=KUBEPATH_THEME)
    return _console


def print_banner():
    """Print the kubepath welcome banner."""
    console = get_console()
    console.print(
        "[chapter]"
        r"""
    __          __                     __  __
   / /____  __ / /_   ___   ____  ____ _/ /_/ /_
  / //_/ / / // __ \ / _ \ / __ \/ __ `/ __/ __ \
 / ,<  / /_/ // /_/ //  __// /_/ / /_/ / /_/ / / /
/_/|_| \__,_//_.___/ \___// .___/\__,_/\__/_/ /_/
                        /_/
"""
        "[/chapter]"
    )
    console.print("[info]Learn Kubernetes interactively![/info]\n")
