"""One-off test: connect to Gmail, read the newest unprocessed email, and reply to it.

Run it from the project root:
    uv run python -m scripts.gmail_check
"""

from app.gmail import Gmail, get_body, get_headers

# 1. Log in (refresh token -> access token) and print which mailbox we are in.
gmail = Gmail()
print("Connected as", gmail.address)

# 2. Ask Gmail for IDs of inbox emails without the "ai-processed" label.
#    max_results=1 -> we only want one email for this test.
#    [0] takes the first ID. (This crashes with IndexError if the inbox has
#    no unprocessed email, so send a test email to the demo address first.)
message_id = gmail.list_new_message_ids(max_results=1)[0]

# 3. Fetch that one email in full, then pull out the sender and subject.
message = gmail.get_message(message_id)
headers = get_headers(message)
print(headers["from"], "|", headers.get("subject"))

# 4. Print the first 500 characters of the plain-text body.
print(get_body(message)[:500])

# 5. Reply in the same thread. This really sends an email to the sender.
gmail.send_reply(message, "Thanks, we received your email.")
print("Reply sent")
