"""Run OracleGuard's deterministic offline Agent evaluation suite."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .runner import render_markdown, run_offline_eval


def main() -> int:
    parser = argparse.ArgumentParser(description="Run OracleGuard offline Agent eval cases")
    parser.add_argument("--root", default=".", help="OracleGuard repository root")
    parser.add_argument("--cases", default=None, help="Optional behavior case JSON path")
    parser.add_argument("--json-out", default=None, help="Write full JSON report to this path")
    parser.add_argument("--md-out", default=None, help="Write Markdown summary to this path")
    args = parser.parse_args()

    report = run_offline_eval(Path(args.root), case_path=args.cases)
    data = report.to_dict()
    markdown = render_markdown(report)

    if args.json_out:
        json_path = Path(args.json_out)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.md_out:
        md_path = Path(args.md_out)
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(markdown, encoding="utf-8")

    print(markdown)
    return 0 if report.all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
