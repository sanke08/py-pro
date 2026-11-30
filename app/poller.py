"""The poller: a separate process that checks the inbox every few seconds.

Run it with:
    uv run watchfiles "python -m app.poller" app .env
"""

import logging
import time

from app.config import settings
from app.gmail import Gmail
from app.pipeline import handle_message

# Print log lines with time, level, logger name and message.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("poller")


def poll_once() -> int:
    """Do ONE pass: find new emails, handle each one, return how many were found."""
    gmail = Gmail()  # logs in to Gmail (and makes sure the labels exist)
    message_ids = gmail.list_new_message_ids()  # IDs of unprocessed inbox emails
    for message_id in message_ids:
        try:
            handle_message(gmail, message_id)
        except Exception:
            # One bad email must not stop the loop. It keeps no label,
            # so the next pass tries it again.
            logger.exception("Failed to process %s", message_id)
    return len(message_ids)


def main() -> None:
    """Repeat poll_once() forever, sleeping between passes."""
    logger.info("Polling every %s seconds", settings.poll_interval_seconds)
    while True:
        try:
            count = poll_once()
            if count:
                logger.info("Handled %s new messages", count)
        except Exception:
            # E.g. no internet or an expired token: log it and keep running.
            logger.exception("Poll failed")
        time.sleep(settings.poll_interval_seconds)


# Only start the loop when this file is run directly (python -m app.poller),
# not when another file imports poll_once from it.
if __name__ == "__main__":
    main()
