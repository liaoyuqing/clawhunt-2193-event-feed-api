"""Rewrite evidence logs so no machine-specific absolute path survives."""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

REPLACEMENTS = [
    (str(REPO), "<repo>"),
    (str(REPO.parent), "<work-2193>"),
    (str(REPO.parents[3]), "<workspace>"),
    (str(Path.home()), "<home>"),
]

DRIVE_PATH = re.compile(r"[A-Za-z]:\\")
POSIX_HOME = re.compile(r"(?<!<)/(?:home|Users)/[^\s\"']+")


def clean(path: Path) -> tuple[int, list[str]]:
    text = path.read_text(encoding="utf-8")
    replaced = 0
    for needle, token in REPLACEMENTS:
        for variant in {needle, needle.replace("\\", "/")}:
            count = text.count(variant)
            if count:
                text = text.replace(variant, token)
                replaced += count
    path.write_text(text, encoding="utf-8")
    leftovers = [
        line.strip()
        for line in text.splitlines()
        if DRIVE_PATH.search(line) or POSIX_HOME.search(line)
    ]
    return replaced, leftovers


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: python scripts/sanitize_log.py <log> [<log> ...]")
        return 2
    exit_code = 0
    for raw in argv:
        path = Path(raw)
        if not path.is_file():
            print("missing file:", raw)
            exit_code = 2
            continue
        replaced, leftovers = clean(path)
        print("sanitized:", raw, "| replacements:", replaced, "| unresolved:", len(leftovers))
        for line in leftovers[:5]:
            print("  leftover:", line[:160])
        if leftovers:
            exit_code = 2
    print("absolute path check:", "PASS" if exit_code == 0 else "FAIL")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
