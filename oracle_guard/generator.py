"""Candidate generators for adaptive counterexample search.

All generators emit the same auditable candidate schema. Live model output is
treated as untrusted JSON proposing a restricted AST edit plus a witness; it is
never executed directly. Replay mode is explicitly marked and never called a
new model call.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
MODEL = "gpt-6.2-astra"


@dataclass
class Candidate:
    source: str                    # rule | llm_batch | llm_risk | llm_feedback | replay
    round: int
    risk_id: str
    fault_description: str
    edit: dict
    witness: dict
    expected_original: object = None
    expected_mutant: object = None
    prompt_path: str = ""
    raw_response_path: str = ""
    replay: bool = False
    meta: dict = field(default_factory=dict)


def candidate_hash(c: Candidate) -> str:
    """Dedup key over SEMANTIC content only.

    v3.2 fix (independent audit 5.6): the old key included ``round``, ``risk_id``,
    ``source`` and ``fault_description``, so the SAME edit proposed in a later
    round produced a different hash and slipped past dedup. Only the edit, the
    witness and the expected outputs define what a candidate actually does.
    """
    body = json.dumps({
        "edit": c.edit,
        "witness": c.witness,
        "expected_original": c.expected_original,
        "expected_mutant": c.expected_mutant,
    }, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


# ---------------- deterministic rule generator ----------------

class RuleProvider:
    """Finite AST single-point edits; no model, no token cost."""

    def __init__(self):
        self._cursor = 0

    def generate(self, context: dict, risk: dict, feedback: list[dict] | None = None,
                 mode: str = "rule", n: int = 1) -> list[Candidate]:
        import ast
        src = context["baseline_source"]
        tree = ast.parse(src)
        edits: list[dict] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare) and node.ops:
                edits.append({"op": "flip_compare", "index": len(edits)})
            elif isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
                edits.append({"op": "replace_constant", "index": len(edits), "value": int(node.value) + 1})
        out = []
        for _ in range(n):
            if not edits:
                break
            edit = edits[self._cursor % len(edits)]
            self._cursor += 1
            out.append(Candidate(
                source="rule", round=context.get("round", 0), risk_id=risk.get("risk_id", "GENERIC"),
                fault_description=f"deterministic AST edit {edit['op']} #{edit['index']}",
                edit=edit,
                witness={"args": list(risk.get("witness_args", [])
                                      or context.get("witness_hints", {}).get("args", [])),
                         "kwargs": dict(risk.get("witness_kwargs", {})
                                        or context.get("witness_hints", {}).get("kwargs", {}))},
                expected_original=risk.get("witness_expected"),
                replay=False,
            ))
        return out


# ---------------- replay provider ----------------

class ReplayProvider:
    """Replay previously frozen REAL model responses. Never a new live call."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.rows = [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.cursor = 0

    def generate(self, context: dict, risk: dict, feedback: list[dict] | None = None,
                 mode: str = "replay", n: int = 1) -> list[Candidate]:
        out = []
        for _ in range(n):
            if self.cursor >= len(self.rows):
                break
            row = self.rows[self.cursor]
            self.cursor += 1
            out.append(Candidate(source="replay", round=context.get("round", 0),
                                 risk_id=row.get("risk_id", risk.get("risk_id", "GENERIC")),
                                 fault_description=row.get("fault_description", "replayed candidate"),
                                 edit=row["edit"], witness=row["witness"],
                                 expected_original=row.get("expected_original"),
                                 expected_mutant=row.get("expected_mutant"),
                                 raw_response_path=str(self.path), replay=True,
                                 meta={"replay_row": self.cursor}))
        return out


# ---------------- live model provider ----------------

def _edit_slots(source: str) -> str:
    import ast
    tree = ast.parse(source)
    slots = []
    ci = cc = cmp_i = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, int) and not isinstance(node.value, bool):
                slots.append({"op": "replace_constant", "index": ci, "current": node.value})
                ci += 1
            elif isinstance(node.value, str):
                slots.append({"op": "replace_string", "index": cc, "current": node.value})
                cc += 1
        elif isinstance(node, ast.Compare) and node.ops:
            slots.append({"op": "flip_compare", "index": cmp_i, "current": type(node.ops[0]).__name__})
            cmp_i += 1
    return json.dumps(slots[:40], ensure_ascii=False)


def build_prompt(context: dict, risk: dict, feedback: list[dict], mode: str, n: int) -> str:
    diff_note = ""
    if mode in ("llm_risk", "llm_feedback"):
        diff_note = "Structural risk hint:\n" + json.dumps(risk, ensure_ascii=False, indent=2)
    feedback_note = ""
    if mode == "llm_feedback":
        feedback_note = "Recent execution feedback (must change your next candidates):\n" + \
            json.dumps(feedback[-4:], ensure_ascii=False, indent=2)
    difference_note = ""
    if mode == "llm_batch":
        difference_note = "You are NOT given T0/T1 differences. Generate general semantic mutants."
    else:
        difference_note = "You are given reviewed T0/T1 source and one structural risk hint."
    return f"""You propose bounded semantic mutants for a Python acceptance experiment.
{difference_note}
Do not use shell commands, file writes, imports, I/O, network, reflection, test names or labels as hints.
Output ONLY a JSON array with exactly {n} object(s). Do not return an empty array unless no safe local edit exists. Each object must use this schema:
{{
  "risk_id": "{risk.get('risk_id', 'GENERIC')}",
  "fault_description": "one short sentence about the behavior to break",
  "edit": {{"op": "flip_compare" | "replace_constant" | "replace_string", "index": 0, "value": 0}},
  "witness": {{"args": [...], "kwargs": {{}}}},
  "expected_original": <literal>,
  "expected_mutant": <literal>
}}
The edit must be one local AST change to the target function. Prefer behaviorally meaningful edits;
do not merely hard-code the witness value. Prefer an edit slot from the list below.

Allowed edit slots (index is per op and must be copied exactly):
{_edit_slots(context['baseline_source'])}

Target function: {context['function']}
Baseline source:
{context['baseline_source']}

Reviewed T0:
{context['t0_source']}

Reviewed T1:
{context['t1_source']}

{diff_note}
{feedback_note}
"""


class LiveProvider:
    """Real non-interactive model call through the already authorized Codex CLI."""

    def __init__(self, out_dir: Path, model: str = MODEL, replay_file: Path | None = None):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.model = model
        self.replay_file = Path(replay_file) if replay_file else None
        if self.replay_file and not self.replay_file.is_file():
            raise FileNotFoundError(self.replay_file)
        self.replay = ReplayProvider(self.replay_file) if self.replay_file else None
        self.calls = 0

    def generate(self, context: dict, risk: dict, feedback: list[dict],
                 mode: str, n: int = 1) -> list[Candidate]:
        if self.replay is not None:
            cands = self.replay.generate(context, risk, n)
            for c in cands:
                c.source = "replay"
                c.meta["replayed_from"] = str(self.replay_file)
            return cands
        prompt = build_prompt(context, risk, feedback, mode, n)
        idx = self.calls
        self.calls += 1
        ppath = self.out_dir / f"prompt_{mode}_{idx:02d}.txt"
        rpath = self.out_dir / f"raw_response_{mode}_{idx:02d}.txt"
        ppath.write_text(prompt, encoding="utf-8")
        cmd = ["codex", "exec", "--skip-git-repo-check", "-m", self.model,
               "-s", "read-only", "-o", str(rpath), "-"]
        started = time.monotonic()
        try:
            proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=240)
            if not rpath.exists():
                rpath.write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            (self.out_dir / f"model_error_{idx:02d}.txt").write_text(str(exc), encoding="utf-8")
            return []
        elapsed = round(time.monotonic() - started, 3)
        raw = rpath.read_text(encoding="utf-8") if rpath.exists() else ""
        parsed = _parse_json_array(raw)
        out = []
        for row in parsed[:n]:
            out.append(Candidate(
                source=mode, round=context.get("round", 0),
                risk_id=str(row.get("risk_id", risk.get("risk_id", "GENERIC"))),
                fault_description=str(row.get("fault_description", "model proposal")),
                edit=row.get("edit", {}), witness=row.get("witness", {}),
                expected_original=row.get("expected_original"),
                expected_mutant=row.get("expected_mutant"),
                prompt_path=str(ppath), raw_response_path=str(rpath), replay=False,
                meta={"model": self.model, "elapsed_s": elapsed,
                      "exit_code": proc.returncode, "raw_sha256": hashlib.sha256(raw.encode()).hexdigest()},
            ))
        (self.out_dir / f"model_call_{idx:02d}.json").write_text(json.dumps({
            "mode": mode, "model": self.model, "prompt": str(ppath), "raw": str(rpath),
            "elapsed_s": elapsed, "exit_code": proc.returncode,
            "parsed_candidates": len(out), "raw_sha256": hashlib.sha256(raw.encode()).hexdigest(),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        return out


def _parse_json_array(raw: str) -> list[dict]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end <= start:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                obj = json.loads(text[start:end + 1])
                return [obj]
            except Exception:  # noqa: BLE001
                return []
        return []
    try:
        value = json.loads(text[start:end + 1])
        return value if isinstance(value, list) else [value]
    except Exception:  # noqa: BLE001
        return []
