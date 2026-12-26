from __future__ import annotations

import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen

import pytest

from oracle_guard.agent import web
from oracle_guard.agent.knowledge import (
    EVIDENCE_OBSERVED,
    EVIDENCE_VERIFIED,
    KnowledgeRecord,
    KnowledgeStore,
    compare,
    harvest_task,
    load_cases,
    load_records,
    search,
    tokenize,
)

REPO = Path(__file__).resolve().parents[1]
SEED = REPO / "eval" / "knowledge_seed.jsonl"
CASES = REPO / "eval" / "retrieval_cases.json"


@pytest.fixture
def client(tmp_path: Path):
    httpd = web.serve(tmp_path, host="127.0.0.1", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address
    try:
        yield f"http://{host}:{port}", tmp_path
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def _record(record_id: str, text: str, *, evidence: str = EVIDENCE_VERIFIED, mutants=None) -> KnowledgeRecord:
    return KnowledgeRecord(
        record_id=record_id,
        kind="core_rule",
        title=record_id,
        text=text,
        evidence_status=evidence,
        source="test",
        mutant_ids=list(mutants or []),
    )


def test_store_persists_and_dedupes_records(tmp_path: Path):
    store = KnowledgeStore(tmp_path)
    record = _record("rule_a", "空列表边界断言")
    assert store.add(record) is True
    assert store.add(record) is False
    assert store.size() == 1
    reloaded = KnowledgeStore(tmp_path).all()
    assert reloaded[0].record_id == "rule_a"
    assert reloaded[0].evidence_status == EVIDENCE_VERIFIED


def test_harvest_separates_verified_from_unverified(tmp_path: Path):
    task_id = "og_test_task"
    round1 = tmp_path / "agent_runs" / task_id / "repairs" / "round_1"
    round2 = tmp_path / "agent_runs" / task_id / "repairs" / "round_2"
    round1.mkdir(parents=True)
    round2.mkdir(parents=True)
    (round1 / "repair_result.json").write_text(
        json.dumps(
            {
                "round": 1,
                "status": "REPAIR_VERIFIED",
                "core_decision": "NO_OBSERVED_REGRESSION",
                "retained": ["M010", "M012"],
                "gained": ["M006"],
                "lost": [],
                "mutation_score": {"t0": 0.63, "t1": 1.0},
            }
        ),
        encoding="utf-8",
    )
    (round1 / "patch_review.json").write_text(json.dumps({"approved": True}), encoding="utf-8")
    (round1 / "patch_candidate.json").write_text(
        json.dumps({"target_path": "t1_test.py", "evidence_refs": ["M012"]}), encoding="utf-8"
    )
    (round2 / "repair_result.json").write_text(
        json.dumps(
            {
                "round": 2,
                "status": "REPAIR_BUDGET_EXHAUSTED",
                "core_decision": "REGRESSION",
                "retained": [],
                "gained": [],
                "lost": ["M012"],
            }
        ),
        encoding="utf-8",
    )
    (round2 / "patch_review.json").write_text(json.dumps({"approved": True}), encoding="utf-8")

    records = harvest_task(tmp_path, task_id)

    by_id = {record.record_id: record for record in records}
    assert by_id[f"rep_{task_id}_r1"].evidence_status == EVIDENCE_VERIFIED
    assert by_id[f"rep_{task_id}_r1"].mutant_ids == ["M006", "M012"]
    assert by_id[f"rep_{task_id}_r2"].evidence_status == EVIDENCE_OBSERVED
    assert by_id[f"rep_{task_id}_r2"].kind == "failure_mode"


def test_search_modes_and_evidence_threshold():
    records = [
        _record("rule_verified", "候选哈希按 UTF-8 字节计算", mutants=["M012"]),
        _record(
            "mode_observed",
            "候选哈希按 UTF-8 字节计算，Windows 换行导致不一致",
            evidence=EVIDENCE_OBSERVED,
        ),
    ]
    assert search(records, "哈希 字节", mode="none") == []

    verified_only = search(records, "哈希 字节", mode="hybrid")
    assert [hit["record_id"] for hit in verified_only] == ["rule_verified"]

    with_observed = search(records, "哈希 字节", mode="hybrid", min_evidence=EVIDENCE_OBSERVED)
    assert {hit["record_id"] for hit in with_observed} == {"rule_verified", "mode_observed"}

    with pytest.raises(ValueError):
        search(records, "哈希", mode="vector")


def test_hybrid_boost_ranks_mutant_match_first():
    records = [
        _record("generic_rule", "修复丢失的变异体需要补断言并复验", mutants=[]),
        _record("mutant_rule", "修复丢失的变异体需要补断言并复验", mutants=["M012"]),
    ]
    hits = search(records, "M012 丢失 怎么修", mode="hybrid")
    assert hits[0]["record_id"] == "mutant_rule"
    assert any(item.startswith("mutant M012") for item in hits[0]["why"])


def test_tokenize_keeps_ascii_and_cjk_bigrams():
    tokens = tokenize("M012 空列表 hash")
    assert "m012" in tokens
    assert "空列" in tokens
    assert "hash" in tokens


def test_offline_comparison_uses_real_seed_and_cases():
    records = load_records(SEED)
    cases = load_cases(CASES)
    result = compare(records, cases, k=3)

    assert result["records"] == len(records) == 10
    assert result["cases"] == len(cases) == 10
    assert result["modes"]["none"]["recall_at_k"] == 0.0
    assert result["modes"]["keyword"]["recall_at_k"] >= 0.9
    assert result["modes"]["hybrid"]["recall_at_k"] >= 0.9
    # The only unverified-on-purpose case must miss under the VERIFIED threshold.
    assert [item["case_id"] for item in result["modes"]["hybrid"]["misses"]] == ["C009"]

    relaxed = compare(records, cases, k=3, min_evidence=EVIDENCE_OBSERVED)
    assert relaxed["modes"]["keyword"]["recall_at_k"] == 1.0


def test_knowledge_endpoint_returns_ranked_hits(client):
    base, repo = client
    (repo / "eval").mkdir(parents=True, exist_ok=True)
    (repo / "eval" / "knowledge_seed.jsonl").write_text(
        SEED.read_text(encoding="utf-8"), encoding="utf-8"
    )

    with pytest.raises(HTTPError) as invalid:
        urlopen(base + "/api/knowledge?q=test&mode=vector", timeout=10)
    assert invalid.value.code == 400

    url = base + "/api/knowledge?q=" + quote("M012 边界丢失 怎么修") + "&top_k=3"
    with urlopen(url, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8"))
    assert response.status == 200
    assert payload["mode"] == "hybrid"
    assert payload["hits"]
    assert payload["hits"][0]["record_id"] == "case_s01_m012"
