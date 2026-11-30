"""Guards: plain-Python checks that run BEFORE the bot replies to anything.

Without them the bot could answer its own emails, or an out-of-office
auto-reply, and two machines would email each other forever.
"""

from email.utils import parseaddr


def skip_reason(message: dict, headers: dict[str, str], own_address: str) -> str | None:
    """Return why the bot must NOT answer this message, or None when it may."""
    # 1. Gmail marks every email we sent with the SENT label.
    if "SENT" in message.get("labelIds", []):
        return "sent by us"

    # 2. The sender is our own address. parseaddr("Alex <a@x.com>") -> ("Alex", "a@x.com").
    if parseaddr(headers.get("from", ""))[1].lower() == own_address.lower():
        return "from our own address"

    # 3. Auto-Submitted is set on out-of-office replies and mailer daemons (RFC 3834).
    #    "no" (or missing) means a human wrote it; anything else is automatic.
    auto_submitted = headers.get("auto-submitted", "no").strip().lower()
    
    if auto_submitted != "no":
        return f"auto-submitted: {auto_submitted}"

    # 4. Newsletters and mailing lists often set Precedence: bulk / list / junk.
    if headers.get("precedence", "").strip().lower() in {"bulk", "list", "junk"}:
        return "bulk or list mail"

    # All clear: it is safe to reply.
    return None
