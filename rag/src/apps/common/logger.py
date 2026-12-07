from __future__ import annotations

import logging
import sys

from config import debug

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def get_logger(name: str = "rag") -> logging.Logger:
    """stdlib logger writing to stdout (DEBUG level when DEBUG=1, INFO otherwise)."""
    log = logging.getLogger(name)
    if not log.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        log.addHandler(handler)
        log.setLevel(logging.DEBUG if debug.get() else logging.INFO)
        log.propagate = False
    return log
