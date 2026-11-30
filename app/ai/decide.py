"""The decision: the model PROPOSES, this code DECIDES.

Knows nothing about Gmail, so tests and evals can call decide() directly.
"""

from app.ai.agent import write_reply
from app.ai.classifier import classify
from app.ai.rules import CUSTOMER_STEPS, resolve_issue
from app.ai.schemas import Decision


def decide(thread: str, has_attachments: bool = False) -> Decision:
    classification = classify(thread)

    def escalate(reason: str, proposed_action: str | None = None) -> Decision:
        # When escalating we still send the customer the classifier's holding reply.
        return Decision(
            action="escalate",
            section=classification.section,
            reply=classification.acknowledgement,
            reason=reason,
            proposed_action=proposed_action,
        )

    # 1. We cannot read attachments (photos, PDFs), so a human must look.
    if has_attachments:
        return escalate("email has attachments")

    # 2. The classifier already says a human is needed.
    if classification.needs_human:
        return escalate(classification.reason)

    # 3. Ask the agent for a draft.
    draft = write_reply(thread, classification)
    if draft.action == "escalate":
        return escalate(draft.reasoning)
    if not draft.enough_information:
        return escalate("the knowledge base does not answer this")

    reply = draft.reply

    # 4. Product problems: Python rules choose the next step, not the model.
    if draft.issue:
        step = resolve_issue(draft.issue)
        if step not in CUSTOMER_STEPS:
            return escalate(f"needs a colleague: {step}", proposed_action=step)

    # 5. The model must not promise things only a human can do.
    if draft.promises_an_action:
        return escalate("the draft promises an action")

    return Decision(
        action="reply",
        section=classification.section,
        reply=reply,
        reason=draft.reasoning,
    )
