"""ANSI color + style helpers for the File Organizer CLI.

Stdlib only (zero pip dependencies, per spec §1.3). Color is auto-disabled when
the output stream is not a TTY, when the `NO_COLOR` convention
(https://no-color.org) is set, when `$TERM` is `dumb`, or when the user passes
`--no-color`. `CLICOLOR_FORCE` / `FORCE_COLOR` override to force color on.

Usage::

    from cli.colors import Colorizer, supports_color

    c = Colorizer(enabled=supports_color(sys.stdout))
    print(c.green("done"), c.dim("(2.3s)"))
"""

import os
import re
import sys

# --- ANSI escape codes -------------------------------------------------------
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
UNDERLINE = "\033[4m"

RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
BLUE = "\033[34m"
MAGENTA = "\033[35m"
CYAN = "\033[36m"
GRAY = "\033[90m"
BRIGHT_RED = "\033[91m"
BRIGHT_GREEN = "\033[92m"
BRIGHT_YELLOW = "\033[93m"
BRIGHT_CYAN = "\033[96m"

_ANSI_RE = re.compile("\033\\[[0-9;]*m")


def strip_ansi(text: str) -> str:
    """Remove all ANSI SGR escape sequences from *text*."""
    return _ANSI_RE.sub("", text)


def visible_len(text: str) -> int:
    """Length of *text* ignoring ANSI codes — use for column alignment."""
    return len(strip_ansi(text))


def supports_color(stream=None, no_color: bool = False) -> bool:
    """Decide whether color should be emitted on *stream*.

    Precedence: explicit ``no_color`` flag > ``NO_COLOR`` env > ``dumb`` TERM >
    force-on env (``CLICOLOR_FORCE`` / ``FORCE_COLOR``) > TTY check.
    """
    if no_color:
        return False
    env = os.environ
    if env.get("NO_COLOR") is not None:
        return False
    if env.get("TERM") == "dumb":
        return False
    if env.get("CLICOLOR_FORCE") not in (None, "", "0"):
        return True
    if env.get("FORCE_COLOR") not in (None, "", "0"):
        return True
    stream = stream or sys.stdout
    return bool(getattr(stream, "isatty", lambda: False)())


class Colorizer:
    """Apply ANSI styles conditionally. All methods are no-ops when disabled."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        if not self.enabled or not code:
            return text
        return f"{code}{text}{RESET}"

    # --- basic styles ---
    def bold(self, text: str) -> str:
        return self._wrap(BOLD, text)

    def dim(self, text: str) -> str:
        return self._wrap(DIM, text)

    def underline(self, text: str) -> str:
        return self._wrap(UNDERLINE, text)

    # --- foreground colors ---
    def red(self, text: str) -> str:
        return self._wrap(BRIGHT_RED, text)

    def green(self, text: str) -> str:
        return self._wrap(BRIGHT_GREEN, text)

    def yellow(self, text: str) -> str:
        return self._wrap(BRIGHT_YELLOW, text)

    def cyan(self, text: str) -> str:
        return self._wrap(BRIGHT_CYAN, text)

    def blue(self, text: str) -> str:
        return self._wrap(BLUE, text)

    def magenta(self, text: str) -> str:
        return self._wrap(MAGENTA, text)

    def gray(self, text: str) -> str:
        return self._wrap(GRAY, text)

    # --- semantic helpers ---
    def status_label(self, status: str) -> str:
        """Color a MoveRecord status word (moved/would_move/skipped/error)."""
        mapping = {
            "moved": self.green,
            "would_move": self.cyan,
            "skipped": self.yellow,
            "error": self.red,
        }
        fn = mapping.get(status, self.gray)
        return fn(status)
