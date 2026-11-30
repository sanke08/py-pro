"""Handling of one email.

Step 8: guards -> save -> AI decides -> send reply -> (label needs-human if escalated).
"""

import logging
from email.utils import parseaddr

from app import db
from app.ai.decide import decide
from app.gmail import (
    ESCALATED_LABEL,
    PROCESSED_LABEL,
    Gmail,
    format_thread,
    get_body,
    get_headers,
    has_attachments,
)
from app.guards import skip_reason

logger = logging.getLogger(__name__)

# After this many failed tries we give up, so a broken email can't loop forever.
MAX_ATTEMPTS = 3


def handle_message(gmail: Gmail, message_id: str) -> None:
    """Claim the email, process it, and record the outcome."""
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
            gmail.add_label(message_id, PROCESSED_LABEL)
        raise


def process(gmail: Gmail, message_id: str) -> tuple[str, dict]:
    message = gmail.get_message(message_id)
    headers = get_headers(message)

    # Guards first.
    reason = skip_reason(message, headers, gmail.address)
    if reason:
        return "skipped", {"reason": reason}

    sender = parseaddr(headers.get("from", ""))[1]
    ticket_id = db.upsert_ticket(message["threadId"], sender, headers.get("subject", ""))
    db.save_message(ticket_id, message_id, "in", sender, get_body(message))

    # A human already took over this thread: stay out of it.
    thread = gmail.get_thread(message["threadId"])
    if gmail.is_escalated(thread):
        return "skipped", {"reason": "thread is escalated to a human"}

    # Ask the AI (plus rules) what to do.
    decision = decide(format_thread(thread, gmail.address), has_attachments(message))

    # Send the reply (a real answer, or the holding acknowledgement when escalating).
    sent = gmail.send_reply(message, decision.reply)
    db.save_message(ticket_id, sent["id"], "out", gmail.address, decision.reply)

    if decision.action == "escalate":
        gmail.add_label(message_id, ESCALATED_LABEL)
        db.update_ticket(
            ticket_id, "escalated", decision.section, decision.proposed_action
        )
    else:
        db.update_ticket(ticket_id, "answered", decision.section)

    return "processed", decision.model_dump()
