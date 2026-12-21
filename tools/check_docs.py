"""Check the documentation: relative links resolve, and user-facing text avoids internal planning vocabulary.

    python -m tools.check_docs

Links: every relative Markdown link in the repository's .md files must point at an existing file, and a `#anchor`
must match a heading in the target. Wording: README.md, docs/ (except the raw check records) and the
in-app text must not contain the terms listed in BANNED. Exits with status 1 and lists every problem.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {"node_modules", ".venv", ".cache", ".local", ".tmp", "dist", "test-results", ".git", ".pytest_cache"}
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)|!\[[^\]]*\]\(([^)\s]+)\)")
BANNED = [r"\bCV-0\d\b", r"\bM[0-9]\b", r"\bmilestones?\b", r"\bhandoff\b", r"\bledger\b", r"\bthe owner\b",
          r"\bworkspace owner\b", r"\bteach-back\b", r"\blearning checkpoint\b", r"\bthis session\b",
          r"\bAGENTS\.md\b", r"\bsealed scenes?\b", r"\bloopback\b", r"\bprovider-issued\b",
          r"\bso nothing is hidden\b", r"\bhonest limitations\b", r"\bno claim of\b",
          r"\bagent\b", r"\btwelve-project\b", r"\bportfolio program\b", r"\bhand-off\b"]
WORDING = [ROOT / "README.md", *(ROOT / "docs").rglob("*.md")]


def markdown_files() -> list[Path]:
    return [path for path in ROOT.rglob("*.md") if not SKIP & set(path.relative_to(ROOT).parts)]


def anchors(path: Path) -> set[str]:
    found = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            text = line.lstrip("#").strip().lower()
            found.add(re.sub(r"[^\w\- ]", "", text).replace(" ", "-"))
    return found


def check_links() -> list[str]:
    problems = []
    for path in markdown_files():
        for match in LINK.finditer(path.read_text(encoding="utf-8")):
            target = match.group(1) or match.group(2)
            if re.match(r"^[a-z]+:", target) or target.startswith("mailto:"):
                continue
            file_part, _, anchor = target.partition("#")
            resolved = (path.parent / file_part).resolve() if file_part else path
            if ROOT not in resolved.parents and resolved != ROOT:
                problems.append(f"{path.relative_to(ROOT)}: link leaves the repository: {target}")
            elif not resolved.exists():
                problems.append(f"{path.relative_to(ROOT)}: missing {target}")
            elif anchor and resolved.suffix == ".md" and anchor not in anchors(resolved):
                problems.append(f"{path.relative_to(ROOT)}: no heading for #{anchor} in {file_part or path.name}")
    return problems


def check_wording() -> list[str]:
    problems = []
    texts = [(path, path.read_text(encoding="utf-8")) for path in WORDING
             if "evidence" not in path.parts]
    model_path = ROOT / "public" / "shelf-inspector.model.json"
    model = json.loads(model_path.read_text(encoding="utf-8"))
    texts.extend((model_path, "\n".join(messages.values())) for messages in model["locales"].values())
    for path, text in texts:
        prose = re.sub(r"```.*?```|`[^`]*`", "", text, flags=re.DOTALL)
        for pattern in BANNED:
            for found in re.finditer(pattern, prose, flags=re.IGNORECASE):
                problems.append(f"{path.relative_to(ROOT)}: '{found.group(0)}'")
    return problems


def main() -> int:
    problems = check_links() + check_wording()
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problems in {len(markdown_files())} Markdown files and the in-app text")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
