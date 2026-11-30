"""Try the AI decision on one question, without Gmail or the poller.

Run:  uv run python playground/try_pipeline.py
"""

import sys
from pathlib import Path

# Let this file import the `app` package from the project root.
sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.ai.decide import decide  # noqa: E402

QUESTION = """From: Sam <sam@example.com>
Subject: Weight limit

Hi, I weigh 110 kg. Which paddle board should I buy?"""

if __name__ == "__main__":
    print(decide(QUESTION).model_dump_json(indent=2))
