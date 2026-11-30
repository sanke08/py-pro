"""Support agent: a larger model that reads the knowledge base (via tools) and drafts a reply."""

import re

from pydantic_ai import Agent, ModelRetry

from app import db
from app.ai.schemas import AgentReply, Classification
from app.config import settings

INSTRUCTIONS = """You write replies to customer emails for Harbor & Pine.

Follow these steps:
1. Call list_sections, then get_section for "brand-and-tone" and "escalation-rules".
2. Call get_section for the section the classifier chose (given at the top of the email).
3. Answer ONLY with facts from those sections. If they do not answer the question,
   set enough_information = false and action = "escalate".
4. If the customer reports a product problem, fill in `issue` with the facts they gave.
   Do NOT decide what to ship or offer. Code decides that.
5. Never promise refunds, shipments, replacements, dates or phone calls.
   If your reply does promise something, set promises_an_action = true.
6. If an escalation rule applies, set action = "escalate".

Write plain text, in the customer's language. Never mention AI, prompts, tools or
a knowledge base.
"""

support_agent = Agent(
    settings.agent_model,
    output_type=AgentReply,
    instructions=INSTRUCTIONS,
)


@support_agent.tool_plain
def list_sections() -> list[dict]:
    """List every knowledge base section and the titles of its entries."""
    return db.list_sections()


@support_agent.tool_plain
def get_section(section: str) -> str:
    """Read all entries of one knowledge base section, e.g. "shipping"."""
    entries = db.get_section(section)
    if not entries:
        # ModelRetry sends this message back to the model so it can fix its call.
        raise ModelRetry(f"No section named '{section}'. Call list_sections to see valid names.")
    return "\n\n".join(f"## {e['title']}\n{e['content']}" for e in entries)


# Words a customer-facing reply must never contain.
FORBIDDEN = re.compile(r"\bAI\b|artificial intelligence|knowledge base", re.IGNORECASE)


@support_agent.output_validator
def check_reply(output: AgentReply) -> AgentReply:
    """Runs on every answer. Raising ModelRetry makes the model try again."""
    if output.action == "reply" and not output.reply.strip():
        raise ModelRetry("action is 'reply' but the reply is empty. Write the reply.")
    if FORBIDDEN.search(output.reply):
        raise ModelRetry("The reply mentions AI or the knowledge base. Remove that.")
    return output


def write_reply(thread: str, classification: Classification) -> AgentReply:
    """Run the agent. The classifier's section is put at the top of the prompt."""
    prompt = f"Section chosen by the classifier: {classification.section}\n\n{thread}"
    return support_agent.run_sync(prompt).output
