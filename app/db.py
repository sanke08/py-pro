"""Database helpers (Supabase / Postgres).

Every function opens a short connection, runs one SQL statement, and closes it.
"""

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.config import settings


def connect() -> psycopg.Connection:
    # autocommit=True: each statement is saved immediately, no manual commit().
    # row_factory=dict_row: rows come back as dicts ({"id": 1}) instead of tuples.
    return psycopg.connect(settings.database_url, autocommit=True, row_factory=dict_row)


def start_event(gmail_message_id: str) -> dict | None:
    """Claim a message. Returns None when it is already handled or in progress."""
    with connect() as conn:
        # Insert a new event row. If this Gmail ID already exists (the conflict):
        #   - only when the old try FAILED, we take it again (attempts + 1);
        #   - otherwise the "where" is false, nothing happens, and we get None.
        return conn.execute(
            """
            insert into events (gmail_message_id) values (%s)
            on conflict (gmail_message_id) do update
              set attempts = events.attempts + 1, status = 'processing', error = null
              where events.status = 'failed'
            returning id, attempts
            """,
            (gmail_message_id,),
        ).fetchone()


def finish_event(event_id: int, status: str, result: dict) -> None:
    """Mark an event done ('processed' or 'skipped') and store what we decided."""
    with connect() as conn:
        conn.execute(
            "update events set status = %s, result = %s, processed_at = now() where id = %s",
            (status, Jsonb(result), event_id),
        )


def fail_event(event_id: int, error: str) -> None:
    """Mark an event as failed and keep the error message."""
    with connect() as conn:
        conn.execute(
            "update events set status = 'failed', error = %s where id = %s",
            (error, event_id),
        )


def upsert_ticket(gmail_thread_id: str, customer_email: str, subject: str) -> int:
    """Create the ticket for this thread, or reuse it if it exists. Returns its id."""
    with connect() as conn:
        row = conn.execute(
            """
            insert into tickets (gmail_thread_id, customer_email, subject)
            values (%s, %s, %s)
            on conflict (gmail_thread_id) do update set updated_at = now()
            returning id
            """,
            (gmail_thread_id, customer_email, subject),
        ).fetchone()
        return row["id"]


def update_ticket(
    ticket_id: int, status: str, category: str | None = None, proposed_action: str | None = None
) -> None:
    """Change a ticket's status. coalesce keeps the old category if none is given."""
    with connect() as conn:
        conn.execute(
            """
            update tickets
            set status = %s, category = coalesce(%s, category),
                proposed_action = %s, updated_at = now()
            where id = %s
            """,
            (status, category, proposed_action, ticket_id),
        )


def list_sections() -> list[dict]:
    """List every knowledge base section with its entry titles (an index for the AI)."""
    with connect() as conn:
        return conn.execute(
            """
            select section, array_agg(title order by title) as titles
            from knowledge_base
            group by section
            order by section
            """
        ).fetchall()


def get_section(section: str) -> list[dict]:
    """Return all entries (title + content) of one section."""
    with connect() as conn:
        return conn.execute(
            "select title, content from knowledge_base where section = %s order by title",
            (section,),
        ).fetchall()


def save_message(
    ticket_id: int, gmail_message_id: str, direction: str, from_address: str, body: str
) -> None:
    """Save one email ('in' = from customer, 'out' = our reply). Duplicates are ignored."""
    with connect() as conn:
        conn.execute(
            """
            insert into messages (ticket_id, gmail_message_id, direction, from_address, body)
            values (%s, %s, %s, %s, %s)
            on conflict (gmail_message_id) do nothing
            """,
            (ticket_id, gmail_message_id, direction, from_address, body),
        )


# ---------------------------------------------------------------------------
# Dashboard queries (Step 12): read-only lists, plus editing a knowledge base entry.
# ---------------------------------------------------------------------------


def list_events(limit: int = 100) -> list[dict]:
    """Newest events first."""
    with connect() as conn:
        return conn.execute(
            "select * from events order by id desc limit %s", (limit,)
        ).fetchall()


def list_tickets(limit: int = 100) -> list[dict]:
    """Most recently active tickets first."""
    with connect() as conn:
        return conn.execute(
            "select * from tickets order by updated_at desc limit %s", (limit,)
        ).fetchall()


def list_messages(ticket_id: int) -> list[dict]:
    """All emails of one ticket, oldest first (reads like a conversation)."""
    with connect() as conn:
        return conn.execute(
            "select * from messages where ticket_id = %s order by id", (ticket_id,)
        ).fetchall()


def list_knowledge_base() -> list[dict]:
    """Every knowledge base entry, grouped by section."""
    with connect() as conn:
        return conn.execute("select * from knowledge_base order by section, id").fetchall()


def update_knowledge_base_entry(entry_id: int, title: str, content: str) -> dict | None:
    """Edit one entry. Returns the updated row, or None if the id does not exist."""
    with connect() as conn:
        return conn.execute(
            """
            update knowledge_base
            set title = %s, content = %s, updated_at = now()
            where id = %s
            returning *
            """,
            (title, content, entry_id),
        ).fetchone()
