"""Handling of one email.

Step 5: every email is claimed in the database, saved as a ticket + message,
and then labelled. The guards and the AI come in later steps.
"""

import logging
from email.utils import parseaddr

from app import db
from app.gmail import PROCESSED_LABEL, Gmail, get_body, get_headers

logger = logging.getLogger(__name__)

# After this many failed tries we give up, so a broken email can't loop forever.
MAX_ATTEMPTS = 3


def handle_message(gmail: Gmail, message_id: str) -> None:
    """Claim the email, process it, and record the outcome."""
    # Claim it. None means it is already handled (or being handled): just label it and stop.
    event = db.start_event(message_id)
    if event is None:
        gmail.add_label(message_id, PROCESSED_LABEL)
        return
    try:
        status, result = process(gmail, message_id)
        gmail.add_label(message_id, PROCESSED_LABEL)  # label only AFTER success
        db.finish_event(event["id"], status, result)
        logger.info("%s %s %s", message_id, status, result)
    except Exception as error:
        db.fail_event(event["id"], str(error))
        if event["attempts"] >= MAX_ATTEMPTS:
            # Give up: label it so the poller stops picking it up.
            gmail.add_label(message_id, PROCESSED_LABEL)
        raise  # re-raise so the poller logs the error


def process(gmail: Gmail, message_id: str) -> tuple[str, dict]:
    """Save the incoming email. Returns (status, result) for the event row."""
    message = gmail.get_message(message_id)
    headers = get_headers(message)
    # "Alex <alex@example.com>" -> "alex@example.com"
    sender = parseaddr(headers.get("from", ""))[1]

    # One ticket per Gmail thread, many messages per ticket.
    ticket_id = db.upsert_ticket(message["threadId"], sender, headers.get("subject", ""))
    db.save_message(ticket_id, message_id, "in", sender, get_body(message))
    return "processed", {"action": "saved"}
