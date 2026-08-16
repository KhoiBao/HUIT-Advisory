import logging
import os
from logging.handlers import RotatingFileHandler


LOG_FORMAT = '%(asctime)s [%(levelname)s] %(name)s %(message)s'
MAX_LOG_BYTES = 10 * 1024 * 1024
BACKUP_COUNT = 5


def get_log_dir() -> str:
    log_dir = os.getenv('CHATBOT_LOG_DIR') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs')
    os.makedirs(log_dir, exist_ok=True)
    return log_dir


def attach_rotating_file_handler(
    logger: logging.Logger,
    filename: str,
    level: int = logging.INFO,
    propagate: bool = False,
) -> str:
    log_path = os.path.join(get_log_dir(), filename)
    resolved_log_path = os.path.abspath(log_path)

    for handler in logger.handlers:
        if isinstance(handler, RotatingFileHandler) and getattr(handler, 'baseFilename', None) == resolved_log_path:
            logger.setLevel(level)
            logger.propagate = propagate
            return resolved_log_path

    handler = RotatingFileHandler(
        resolved_log_path,
        maxBytes=MAX_LOG_BYTES,
        backupCount=BACKUP_COUNT,
    )
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))

    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = propagate
    return resolved_log_path


def attach_stream_handler(
    logger: logging.Logger,
    level: int = logging.INFO,
    propagate: bool = False,
):
    for handler in logger.handlers:
        if isinstance(handler, logging.StreamHandler) and not isinstance(handler, RotatingFileHandler):
            logger.setLevel(level)
            logger.propagate = propagate
            return

    handler = logging.StreamHandler()
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = propagate


def build_file_logger(name: str, filename: str, level: int = logging.INFO, include_stream: bool = False) -> logging.Logger:
    logger = logging.getLogger(name)
    attach_rotating_file_handler(logger, filename, level=level, propagate=False)
    if include_stream:
        attach_stream_handler(logger, level=level, propagate=False)
    return logger
