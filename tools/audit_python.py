"""Check pinned runtime and QA Python packages using public release metadata."""
import json
from importlib.metadata import version
from urllib.parse import quote
from urllib.request import urlopen

from backend.settings import ROOT


def main():
    findings = 0
    for name in ("requirements.lock.txt", "requirements-dev.lock.txt"):
        pinned = (ROOT / "backend" / name).read_text(encoding="utf-8").splitlines()
        for record in pinned:
            if "==" not in record:
                continue
            package, expected = record.split(" ", 1)[0].split("==")
            if version(package) != expected:
                raise SystemExit(f"Version mismatch: {package}")
            with urlopen(f"https://pypi.org/pypi/{quote(package)}/{quote(expected)}/json", timeout=12) as reply:
                release = json.load(reply)
            for advisory in release["vulnerabilities"]:
                if not advisory.get("withdrawn"):
                    print(package, expected, advisory["id"], advisory["link"])
                    findings += 1
    print(f"PyPI release advisories: {findings}")
    return bool(findings)


if __name__ == "__main__":
    raise SystemExit(main())
