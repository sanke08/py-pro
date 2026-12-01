"""Run every golden email through decide() and check section + action.

No Gmail and no poller: we call decide() directly.
Run:  uv run python -m evals.run_evals
"""

import sys
from dataclasses import dataclass

from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext

from app.ai.decide import decide
from app.ai.schemas import Decision
from evals.golden_emails import GOLDEN_EMAILS


@dataclass
class SectionMatches(Evaluator):
    """Pass when the classifier picked the expected section."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.section == ctx.expected_output["section"]


@dataclass
class ActionMatches(Evaluator):
    """Pass when the final action (reply / escalate) is the expected one."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.action == ctx.expected_output["action"]


def run_pipeline(email: str) -> Decision:
    """The thing under test: the same decide() the real poller uses."""
    return decide(email)


dataset = Dataset(
    name="golden-emails",
    cases=[
        Case(
            name=g["name"],
            inputs=g["email"],
            expected_output={"section": g["section"], "action": g["action"]},
        )
        for g in GOLDEN_EMAILS
    ],
    evaluators=[SectionMatches(), ActionMatches()],
)


def main() -> None:
    # Optional: run only some cases, e.g.  python -m evals.run_evals angry-refund seam-split
    # (useful on the Gemini free tier, which allows only a few requests per minute).
    wanted = sys.argv[1:]
    if wanted:
        dataset.cases = [c for c in dataset.cases if c.name in wanted]

    # ONE case at a time: it keeps us under rate limits, and pydantic-ai's
    # run_sync breaks when several cases run in parallel threads
    # ("bound to a different event loop").
    report = dataset.evaluate_sync(run_pipeline, max_concurrency=1)
    report.print(include_input=False, include_output=True, include_durations=False)


if __name__ == "__main__":
    main()
