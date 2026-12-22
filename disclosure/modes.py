"""Calling modes shared by the AppWorld disclosure commands."""

DEFAULT_MODE = "ptc"
MODES = ["direct", "ptc"]


def add_mode(parser):
    parser.add_argument("--mode", choices=MODES, default=DEFAULT_MODE, help=f"Calling mode (default: {DEFAULT_MODE})")
