"""CLI: harvest knowledge, query it, or compare retrieval modes offline.

Examples:
    python -m oracle_guard.agent.knowledge --root . --harvest
    python -m oracle_guard.agent.knowledge --root . --query "M012 空列表断言" --mode hybrid
    python -m oracle_guard.agent.knowledge --root . --compare
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .evaluation import compare, load_cases, render_table
from .retrieval import MODE_HYBRID, MODES, search
from .store import KnowledgeStore, harvest_all, load_records

DEFAULT_SEED = "eval/knowledge_seed.jsonl"
DEFAULT_CASES = "eval/retrieval_cases.json"


def _records(root: Path, seed: str, *, harvest: bool) -> list:
    store = KnowledgeStore(root)
    if harvest:
        summary = harvest_all(root, store)
        print(
            f"harvest: scanned={summary['scanned_tasks']} added={summary['added']} "
            f"total={summary['total']}",
            file=sys.stderr,
        )
    return load_records(root / seed, store.path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OracleGuard knowledge memory and retrieval")
    parser.add_argument("--root", default=".")
    parser.add_argument("--seed", default=DEFAULT_SEED, help="curated seed JSONL (repo-relative)")
    parser.add_argument("--cases", default=DEFAULT_CASES, help="retrieval cases JSON (repo-relative)")
    parser.add_argument("--harvest", action="store_true", help="derive records from task audits first")
    parser.add_argument("--query", default="")
    parser.add_argument("--mode", default=MODE_HYBRID, choices=list(MODES))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--min-evidence", default="VERIFIED")
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    records = _records(root, args.seed, harvest=args.harvest)

    if args.compare:
        cases = load_cases(root / args.cases)
        result = compare(records, cases, k=args.top_k, min_evidence=args.min_evidence)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(render_table(result))
        return 0

    if args.query:
        hits = search(
            records,
            args.query,
            mode=args.mode,
            top_k=args.top_k,
            min_evidence=args.min_evidence,
        )
        if args.json:
            print(json.dumps(hits, ensure_ascii=False, indent=2))
        else:
            if not hits:
                print("没有命中的知识记录")
            for index, hit in enumerate(hits, start=1):
                why = ", ".join(hit["why"]) or "-"
                print(f"{index}. [{hit['score']}] {hit['title']} ({hit['evidence_status']})")
                print(f"   {hit['text'][:160]}")
                print(f"   依据: {why}  来源: {hit['source']}")
        return 0

    print(f"知识记录 {len(records)} 条；使用 --query 或 --compare")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
