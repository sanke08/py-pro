"""Gmail helper module.

This file is the only place that talks to the Gmail API. The rest of the app
(the AI support agent) uses it to:
  1. find new customer emails in the inbox,
  2. read them (headers, body, attachments, whole threads),
  3. reply to them,
  4. tag them with labels so we never process the same email twice and so
     humans can see which emails the AI handed off.
"""

import base64
from email.message import EmailMessage

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import settings

# Permission we ask Google for. "gmail.modify" lets us read mail, send mail and
# add/remove labels, but NOT permanently delete mail (safer than full access).
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]

# Label put on every email the AI has already handled. The inbox query below
# excludes it, which is how we avoid answering the same email twice.
PROCESSED_LABEL = "ai-processed"

# Label put on threads the AI could not (or should not) answer. Once a thread
# has it, the AI stays out and a human takes over.
ESCALATED_LABEL = "needs-human"


class Gmail:
    """Small wrapper around the Gmail API for one mailbox."""

    def __init__(self) -> None:
        # Build login credentials from a long-lived "refresh token" stored in
        # settings. We pass token=None because we have no access token yet;
        # Google's library automatically exchanges the refresh token for a
        # short-lived access token the first time we make a request.
        # This avoids needing a browser login every time the app starts.
        creds = Credentials(
            token=None,
            refresh_token=settings.google_refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            scopes=SCOPES,
        )
        # Create the Gmail API client. cache_discovery=False silences a harmless
        # warning about a missing file cache.
        self.service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        # Shortcut: every Gmail call starts with service.users(), so save it.
        self.users = self.service.users()
        # Ask Gmail "who am I?" ("me" = the authenticated account). We keep our
        # own address so we can tell our messages from the customer's later.
        self.address = self.users.getProfile(userId="me").execute()["emailAddress"]
        # Make sure our two labels exist and remember their IDs.
        self.label_ids = self._ensure_labels()

    def _ensure_labels(self) -> dict[str, str]:
        """Create our two labels in Gmail if missing; return {label name: label id}.

        The API needs label *IDs* (not names) when tagging messages, so we
        build a name -> id lookup table here once at startup.
        """
        # Fetch every label that already exists in the mailbox.
        labels = self.users.labels().list(userId="me").execute().get("labels", [])
        ids = {label["name"]: label["id"] for label in labels}
        # Create only the labels that are not there yet (safe to run repeatedly).
        for name in (PROCESSED_LABEL, ESCALATED_LABEL):
            if name not in ids:
                label = self.users.labels().create(userId="me", body={"name": name}).execute()
                ids[name] = label["id"]
        return ids

    def list_new_message_ids(self, max_results: int = 10) -> list[str]:
        """Return IDs of inbox emails the AI has not processed yet.

        The search query is the same syntax as Gmail's search box:
        "in:inbox" = only the inbox, "-label:ai-processed" = skip handled ones.
        max_results caps how many we pick up per run. Only IDs are returned;
        use get_message() to fetch the full content.
        """
        response = self.users.messages().list(
            userId="me",
            q=f"in:inbox -label:{PROCESSED_LABEL}",
            maxResults=max_results,
        ).execute()
        # If there are no matches, Gmail omits the "messages" key entirely,
        # hence .get(..., []).
        return [message["id"] for message in response.get("messages", [])]

    def get_message(self, message_id: str) -> dict:
        """Fetch one email in full (headers, body parts, attachments info)."""
        return self.users.messages().get(userId="me", id=message_id, format="full").execute()

    def get_thread(self, thread_id: str) -> dict:
        """Fetch a whole conversation (all emails in the thread, in full).

        Useful so the AI sees the previous back-and-forth, not just the
        latest message.
        """
        return self.users.threads().get(userId="me", id=thread_id, format="full").execute()

    def add_label(self, message_id: str, name: str) -> None:
        """Attach one of our labels (by name) to a message.

        Used to mark mail as "ai-processed" or "needs-human". Gmail wants the
        label's ID, so we translate the name using self.label_ids.
        """
        self.users.messages().modify(
            userId="me", id=message_id, body={"addLabelIds": [self.label_ids[name]]}
        ).execute()

    def is_escalated(self, thread: dict) -> bool:
        """True if any message in the thread carries the "needs-human" label.

        Once a human has been called in, the AI should stop replying to that
        conversation.
        """
        label_id = self.label_ids[ESCALATED_LABEL]
        return any(label_id in m.get("labelIds", []) for m in thread["messages"])

    def send_reply(self, message: dict, body: str) -> dict:
        """Send `body` as a reply to `message`, inside the same thread.

        To make email clients show it as a proper reply (not a new
        conversation) we must set the right headers.
        """
        headers = get_headers(message)
        subject = headers.get("subject", "")
        reply = EmailMessage()
        # Send to the Reply-To address if the customer set one, else the sender.
        reply["To"] = headers.get("reply-to") or headers["from"]
        # Add "Re: " only if it is not already there (avoids "Re: Re: Re: ...").
        reply["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
        # In-Reply-To = the Message-ID we answer; References = the full chain of
        # earlier Message-IDs. Together they let mail clients group the thread.
        reply["In-Reply-To"] = headers["message-id"]
        reply["References"] = f"{headers.get('references', '')} {headers['message-id']}".strip()
        reply.set_content(body)
        # Gmail's API wants the whole raw email encoded as URL-safe base64.
        raw = base64.urlsafe_b64encode(reply.as_bytes()).decode()
        # Passing threadId keeps the reply in the same Gmail conversation.
        return self.users.messages().send(
            userId="me", body={"raw": raw, "threadId": message["threadId"]}
        ).execute()


def get_headers(message: dict) -> dict[str, str]:
    """Turn a message's header list into a simple dict with lowercase keys.

    Gmail gives headers as [{"name": "From", "value": "..."}, ...]. Lowercasing
    the names lets us write headers["from"] without worrying about "From" vs
    "FROM".
    """
    return {h["name"].lower(): h["value"] for h in message["payload"].get("headers", [])}


def get_body(message: dict) -> str:
    """Extract the plain-text body of an email.

    Emails are a tree of "parts" (e.g. a text version, an HTML version,
    attachments). We search that tree for the first non-empty text/plain part.
    If none exists (HTML-only email), fall back to Gmail's short "snippet".
    """

    def find_text(part: dict) -> str:
        # The body data is base64-encoded, so it must be decoded first.
        data = part.get("body", {}).get("data")
        if part.get("mimeType") == "text/plain" and data:
            # errors="replace" avoids crashing on weird characters.
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
        # Not plain text here: look inside nested child parts (recursion).
        for child in part.get("parts", []):
            if text := find_text(child):
                return text
        return ""

    return find_text(message["payload"]) or message.get("snippet", "")


def has_attachments(message: dict) -> bool:
    """True if the email has at least one attached file.

    Attachments are parts that have a filename; we check every part of the
    message, including nested ones. (Likely used to decide whether the AI
    should hand the email to a human, since it can't read attachments.)
    """

    def walk(part: dict) -> bool:
        # This part has a filename, or any of its children (recursively) does.
        return bool(part.get("filename")) or any(walk(p) for p in part.get("parts", []))

    return walk(message["payload"])


def strip_quoted(text: str) -> str:
    """Drop the quoted earlier messages that mail clients add below a reply."""
    lines = []
    for line in text.splitlines():
        # "On Mon, Jan 1, ... wrote:" marks the start of the quoted history;
        # everything after it is old content, so stop reading.
        if line.startswith("On ") and line.rstrip().endswith("wrote:"):
            break
        # Lines starting with ">" are quoted text too; skip them.
        if not line.startswith(">"):
            lines.append(line)
    return "\n".join(lines).strip()


def format_thread(thread: dict, own_address: str) -> str:
    """Render a Gmail thread as plain text, oldest message first.

    This is the transcript handed to the AI so it can see the whole
    conversation, with each message labelled by who wrote it.
    """
    first = get_headers(thread["messages"][0])
    parts = [f"Subject: {first.get('subject', '')}"]
    for message in thread["messages"]:
        sender = get_headers(message).get("from", "")
        # If the sender is our own mailbox it's the support team; otherwise
        # it's the customer.
        role = "Harbor & Pine support" if own_address.lower() in sender.lower() else "Customer"
        # strip_quoted removes repeated quoted history so each message appears
        # only once in the transcript.
        parts.append(f"{role} ({sender}):\n{strip_quoted(get_body(message))}")
    return "\n\n".join(parts)
