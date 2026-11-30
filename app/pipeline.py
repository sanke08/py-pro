"""Handling of one email.

For now the pipeline only logs the email and labels it as processed.
Later steps add the database, the guards and the AI here.
"""

import logging

from app.gmail import PROCESSED_LABEL, Gmail, get_headers

# A logger named after this file ("app.pipeline"), so log lines show where they came from.
logger = logging.getLogger(__name__)


def handle_message(gmail: Gmail, message_id: str) -> None:
    """Handle one new email: read it, log it, then mark it as processed."""
    # Fetch the full email and pull out its headers (From, Subject, ...).
    message = gmail.get_message(message_id)
    headers = get_headers(message)

    # Log who wrote to us and what the subject is.
    logger.info("New email from %s: %s", headers.get("from"), headers.get("subject"))

    # Stamp the email as done. Because this is the LAST line, an email that
    # crashes above never gets the label and is retried on the next poll.
    gmail.add_label(message_id, PROCESSED_LABEL)
