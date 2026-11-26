"""
Application Bootstrap and Environment Initialization
"""
import logging
import os
import sys

LOG_FILE = os.path.join(os.path.expanduser("~"), ".ghosttalk.log")


def setup_logging(verbose: bool = False) -> None:
    """
    Configures logging to the terminal (when there is one) and to ~/.ghosttalk.log.

    The packaged Windows exe is built without a console, so sys.stdout is None there.
    The log file is then the only place to look when something goes wrong.
    """
    level = logging.DEBUG if verbose else logging.INFO
    format_str = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    handlers: list = []
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))
    try:
        handlers.append(logging.FileHandler(LOG_FILE, mode="w", encoding="utf-8"))
    except OSError:
        pass  # read-only home directory: keep going without a log file
    logging.basicConfig(level=level, format=format_str, handlers=handlers or None, force=True)
