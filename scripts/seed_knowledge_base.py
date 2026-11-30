"""Load the Markdown files in knowledge_base/ into the knowledge_base table.

Rules:
  - file name (without .md)  -> section   (e.g. "shipping")
  - each "## Heading"        -> one entry (title = heading, content = text below it)

Safe to run again: existing entries are updated, new ones are added.
Run:  uv run python -m scripts.seed_knowledge_base
"""

from pathlib import Path

from app.db import connect

KB_DIR = Path(__file__).resolve().parent.parent / "knowledge_base"


def parse_entries(text: str) -> list[tuple[str, str]]:
    """Split a Markdown file into (title, content) pairs at each '## ' heading."""
    entries = []
    title = None
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if title:
                entries.append((title, "\n".join(lines).strip()))
            title = line[3:].strip()
            lines = []
        else:
            lines.append(line)
    if title:
        entries.append((title, "\n".join(lines).strip()))
    return entries


def main() -> None:
    count = 0
    with connect() as conn:
        for path in sorted(KB_DIR.glob("*.md")):
            section = path.stem
            for title, content in parse_entries(path.read_text(encoding="utf-8")):
                conn.execute(
                    """
                    insert into knowledge_base (section, title, content)
                    values (%s, %s, %s)
                    on conflict (section, title) do update
                      set content = excluded.content, updated_at = now()
                    """,
                    (section, title, content),
                )
                count += 1
    print(f"Seeded {count} entries from {KB_DIR}")


if __name__ == "__main__":
    main()
