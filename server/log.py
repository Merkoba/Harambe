from __future__ import annotations

# Standard
import logging
from typing import Any


logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
file_handler = logging.FileHandler("debug.log")
file_handler.setLevel(logging.DEBUG)
formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)


def info(msg: Any) -> None:
    logger.info(msg)


def error(msg: Any) -> None:
    logger.error(msg)
