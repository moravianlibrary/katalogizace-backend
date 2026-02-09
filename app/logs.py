import logging
import logging.config


LOGGING_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "message_only": {
            "format": "%(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "rich.logging.RichHandler",
            "level": "INFO",
            "formatter": "message_only",
            "rich_tracebacks": True,
            "tracebacks_show_locals": False,
            "show_time": True,
            "show_level": True,
            "show_path": False,
        }
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
    # Ensure uvicorn loggers propagate to root so they use RichHandler.
    "loggers": {
        "uvicorn": {"level": "INFO", "propagate": True, "handlers": []},
        "uvicorn.error": {"level": "INFO", "propagate": True, "handlers": []},
        "uvicorn.access": {"level": "INFO", "propagate": True, "handlers": []},
    },
}


def setup_logging() -> None:
    logging.config.dictConfig(LOGGING_CONFIG)

    logger = logging.getLogger("uvicorn.error")
    logger.info("Hello! Rich logging is set up.")
