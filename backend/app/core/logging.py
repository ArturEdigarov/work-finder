import logging

import structlog


def configure_logging(level: int = logging.INFO) -> None:
    """JSON logs. Never log personal data (emails, CV content) — log ids instead."""
    logging.basicConfig(level=level, format="%(message)s")
    # Logs every URL at INFO, and search URLs contain the user's city and profession.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.stdlib.LoggerFactory(),
    )
