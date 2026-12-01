"""The web app: a small JSON API for the dashboard, plus the dashboard page itself.

Run it with:
    uv run fastapi dev app/main.py
Then open http://127.0.0.1:8000
"""

import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import db
from app.config import settings
from app.poller import poll_once

app = FastAPI(title="AI customer support")

# auto_error=False: with no login header we return 401 ourselves, so the browser
# does not pop up its own ugly login box (our page has its own login form).
security = HTTPBasic(auto_error=False)


def require_login(credentials: HTTPBasicCredentials | None = Depends(security)) -> None:
    """Allow the request only with the right username and password."""
    ok = (
        credentials is not None
        and settings.dashboard_password != ""  # empty password = nobody can log in
        # compare_digest compares in constant time, so timing can't leak the password
        and secrets.compare_digest(credentials.username, settings.dashboard_username)
        and secrets.compare_digest(credentials.password, settings.dashboard_password)
    )
    if not ok:
        raise HTTPException(status_code=401, detail="Not authenticated")


# Every route in this router needs the login.
api = APIRouter(prefix="/api", dependencies=[Depends(require_login)])


@api.get("/login")
def login() -> dict:
    """The login form calls this just to test the username and password."""
    return {"ok": True}


@api.get("/events")
def events() -> list[dict]:
    return db.list_events()


@api.get("/tickets")
def tickets() -> list[dict]:
    return db.list_tickets()


@api.get("/tickets/{ticket_id}/messages")
def ticket_messages(ticket_id: int) -> list[dict]:
    return db.list_messages(ticket_id)


@api.get("/knowledge-base")
def knowledge_base() -> list[dict]:
    return db.list_knowledge_base()


class EntryUpdate(BaseModel):
    """The JSON body the dashboard sends when you save a knowledge base entry."""

    title: str
    content: str


@api.put("/knowledge-base/{entry_id}")
def update_entry(entry_id: int, body: EntryUpdate) -> dict:
    row = db.update_knowledge_base_entry(entry_id, body.title, body.content)
    if row is None:
        raise HTTPException(status_code=404, detail="Entry not found")
    return row


@api.post("/poll")
def poll_now() -> dict:
    """'Check inbox now' button: run one poller pass immediately."""
    return {"messages": poll_once()}


app.include_router(api)


# Public, no login: handy to check that the server is alive.
@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# Serve the dashboard page (dashboard/index.html) at "/".
# Mounted LAST so the /api and /health routes above win.
DASHBOARD_DIR = Path(__file__).resolve().parent.parent / "dashboard"
if DASHBOARD_DIR.exists():
    app.mount("/", StaticFiles(directory=DASHBOARD_DIR, html=True), name="dashboard")
