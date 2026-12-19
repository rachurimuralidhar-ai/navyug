"""Structured logging for backend."""
import logging
import sys
import uuid as uuid_mod
from pythonjsonlogger import jsonlogger

# Correlation ID middleware hook
def configure_logging(app=None):
    """Set up JSON-structured logging."""
    handler = logging.StreamHandler(sys.stdout)
    formatter = jsonlogger.JsonFormatter(
        '%(timestamp)s %(levelname)s %(name)s %(correlation_id)s %(message)s'
    )
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)

    # Remove any existing handlers from other modules to avoid duplication
    for handler in root.handlers:
        if not isinstance(handler, logging.StreamHandler):
            root.removeHandler(handler)

    root.addHandler(handler)
