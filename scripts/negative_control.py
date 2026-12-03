"""Run the suite with injected defects and prove the checks turn red."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LOG = REPO / "docs" / "checks" / "negative-control.log"

CASES = [
    ("contact_leak", "tests/test_privacy.py", "响应模型被注入 phone 字段时，隐私用例必须失败"),
    ("recap_strict", "tests/test_tabs.py", "回顾分栏把结束边界改成开区间时，刚结束的边界用例必须失败"),
]


def run(args: list[str], mode: str | None = None) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = "."
    if mode:
        env["MUTATION_MODE"] = mode
    else:
        env.pop("MUTATION_MODE", None)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--no-header", *args],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        env=env,
    )
    output = (result.stdout or "") + (result.stderr or "")
    summary = ""
    for line in reversed(output.strip().splitlines()):
        if re.search(r"\d+ (passed|failed)", line):
            summary = line.strip()
            break
    return result.returncode, summary


def main() -> int:
    lines = [
        "# Negative control: every check must be able to fail",
        "# columns: 场景 | 命令 | 退出码 | 期望 | 结论",
    ]
    ok = True
    code, summary = run([])
    lines.append(
        "baseline | python -m pytest -q | " + str(code) + " | 0 failures | "
        + ("PASS " + summary if code == 0 else "FAIL " + summary)
    )
    ok = ok and code == 0
    for mode, target, expectation in CASES:
        args = ["-p", "tests.mutation_plugin", target]
        code, summary = run(args, mode)
        failed = bool(re.search(r"\d+ failed", summary))
        good = code != 0 and failed
        ok = ok and good
        lines.append(
            mode + " | MUTATION_MODE=" + mode + " python -m pytest -q -p tests.mutation_plugin "
            + target + " | " + str(code) + " | " + expectation + " | "
            + ("PASS " if good else "FAIL ") + summary
        )
    lines.append("RESULT: " + ("PASS" if ok else "FAIL") + " | injected defects detected: "
                 + str(sum(1 for mode, _, _ in CASES)))
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for line in lines:
        print(line)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
