"""Business rules in plain Python. No AI here: the same facts always give the same step.

The agent only reports the facts (an Issue). These rules choose what happens next.
There is no order system, so nothing ships automatically: the step is saved as
`proposed_action` and a colleague carries it out.
"""

from app.ai.schemas import Issue

# Steps that are safe to tell the customer about directly (they only ask for something).
CUSTOMER_STEPS = {"valve-check", "ask-details"}


def resolve_issue(issue: Issue) -> str:
    """Return the next step. Steps we cannot send to the customer need an order number."""
    step = next_step(issue)
    if step not in CUSTOMER_STEPS and step != "escalate" and not issue.order_number:
        return "ask-details"
    return step


def next_step(issue: Issue) -> str:
    if issue.product == "paddle-board":
        if issue.problem == "missing-accessory":
            return "ship-part"
        if issue.problem == "slow-leak":
            if not issue.valve_checked:
                return "valve-check"
            if issue.days_since_delivery is None:
                return "ask-details"
            return "new-board" if issue.days_since_delivery <= 30 else "patch-kit"

    if issue.product == "shelving":
        if issue.problem == "missing-hardware":
            return "ship-hardware-kit"
        if issue.problem == "wrong-finish":
            return "exchange"
        if issue.problem == "damaged-frame":
            return "full-replacement"
        if issue.problem == "damaged-panels":
            if not issue.part_numbers:
                return "ask-details"
            return "ship-panels" if len(issue.part_numbers) <= 2 else "full-replacement"

    # Anything else (e.g. a seam split on a board) is for a human.
    return "escalate"
