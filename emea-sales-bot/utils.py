import logging
import os
import time
from logging.handlers import RotatingFileHandler
from typing import Any, Callable, Optional

_cache: dict[str, tuple[float, Any]] = {}
CACHE_TTL_SECONDS = 30 * 60  # 30 minutes


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)

    os.makedirs("logs", exist_ok=True)
    file_handler = RotatingFileHandler(
        "logs/bot.log", maxBytes=5 * 1024 * 1024, backupCount=3
    )
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger


def normalise_name(name: str) -> str:
    return name.strip().lower()


def build_adr_name_map(adr_names_csv: str) -> dict[str, str]:
    """Return {normalised_name: display_name} from comma-separated ADR_NAMES."""
    names = [n for n in adr_names_csv.split(",") if n.strip()]
    return {normalise_name(n): n.strip() for n in names}


def cached(key: str, fetch_fn: Callable[[], Any]) -> Any:
    now = time.monotonic()
    if key in _cache:
        ts, value = _cache[key]
        if now - ts < CACHE_TTL_SECONDS:
            return value
    value = fetch_fn()
    _cache[key] = (now, value)
    return value


def invalidate_cache(key: Optional[str] = None) -> None:
    if key:
        _cache.pop(key, None)
    else:
        _cache.clear()
