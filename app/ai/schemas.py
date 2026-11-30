"""Shapes of the data the AI models must return.

Pydantic AI forces the model's answer into these classes. If the answer does not
fit (wrong field, value not in the allowed list), it is rejected and retried.
"""

from typing import Literal

from pydantic import BaseModel

Section = Literal["paddle-boards", "shelving", "returns-and-warranty", "shipping", "other"]


class Classification(BaseModel):
    """Output of the small, fast classifier model."""

    section: Section  # which knowledge base section matches this email
    language: str  # language of the customer, e.g. "English"
    needs_human: bool  # True -> do not let the agent answer
    reason: str  # why (shown in the dashboard)
    acknowledgement: str  # short holding reply, used when we escalate


class Issue(BaseModel):
    """Facts about a product problem. The AGENT fills this in; PYTHON decides what to do."""

    product: Literal["paddle-board", "shelving"]
    problem: Literal[
        "missing-accessory",
        "slow-leak",
        "seam-split",
        "missing-hardware",
        "wrong-finish",
        "damaged-frame",
        "damaged-panels",
    ]
    order_number: str | None = None
    days_since_delivery: int | None = None
    valve_checked: bool | None = None
    part_numbers: list[str] = []


class AgentReply(BaseModel):
    """Output of the larger support-agent model."""

    action: Literal["reply", "escalate"]
    reply: str  # the email text to send (empty if escalating)
    reasoning: str  # short explanation, used when escalating
    enough_information: bool  # did the knowledge base really answer this?
    promises_an_action: bool  # does the reply promise a refund / shipment / call?
    issue: Issue | None = None  # filled in for product problems


class Decision(BaseModel):
    """The final decision made by Python code (see decide.py)."""

    action: Literal["reply", "escalate"]
    section: Section
    reply: str
    reason: str
    proposed_action: str | None = None
