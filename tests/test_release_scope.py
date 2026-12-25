from pathlib import Path

from oracle_guard.selfcheck import CORE_TEST_FILES, EXPECTED_CORE_TEST_COUNT


ROOT = Path(__file__).resolve().parents[1]


def test_core_release_scope_excludes_agent_product_tests():
    assert EXPECTED_CORE_TEST_COUNT == 65
    assert len(CORE_TEST_FILES) == 6
    assert all(path.startswith("tests/") for path in CORE_TEST_FILES)
    assert not any("agent" in path for path in CORE_TEST_FILES)
    assert all((ROOT / path).is_file() for path in CORE_TEST_FILES)
