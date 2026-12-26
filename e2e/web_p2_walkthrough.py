"""Focused browser regression for dashboard file/retry workflow additions.

Uses a temporary repository and synthetic task state, so it does not run Core
verification or repair subprocesses. Requires Microsoft Edge and Playwright.
"""

from __future__ import annotations

import json
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

from oracle_guard.agent.web import serve

ROOT = Path(__file__).resolve().parents[1]
SHOT_DIR = ROOT / "docs" / "agent" / "screenshots"
RESULT_JSON = ROOT / "docs" / "agent" / "web_p2_e2e_result.json"

CHECKS: list[dict] = []
CONSOLE_ERRORS: list[str] = []


def record(name: str, ok: bool, detail: str = "", screenshot: str = "") -> None:
    CHECKS.append(
        {
            "name": name,
            "ok": bool(ok),
            "detail": detail[:1000],
            "screenshot": screenshot,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
    )
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail[:180]}")


def write_task(repo: Path, task_id: str, status: str, diagnosis: dict | None = None) -> None:
    task_dir = repo / "agent_runs" / task_id
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "events.jsonl").write_text("", encoding="utf-8")
    task = {
        "task_id": task_id,
        "status": status,
        "request": f"{task_id} synthetic browser fixture",
        "provider": "deterministic",
        "repo_root": str(repo),
        "manifest_path": str(repo / "missing-manifest.json"),
        "task_dir": str(task_dir),
        "events_path": str(task_dir / "events.jsonl"),
        "error": "synthetic failure" if status == "FAILED" else None,
    }
    (task_dir / "task.json").write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")
    if diagnosis is not None:
        (task_dir / "diagnosis.json").write_text(
            json.dumps(diagnosis, ensure_ascii=False, indent=2), encoding="utf-8"
        )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="og-web-p2-") as tmp:
        repo = Path(tmp)
        candidate_dir = repo / "fixtures" / "repairs"
        candidate_dir.mkdir(parents=True)
        (candidate_dir / "S01_M012_repaired_candidate.py").write_text("# candidate\n", encoding="utf-8")

        write_task(repo, "og_p2_failed", "FAILED")
        write_task(
            repo,
            "og_p2_auth",
            "AWAITING_REPAIR_AUTHORIZATION",
            {"lost": ["M012"], "gained": [], "retained": []},
        )

        manifest_file = repo / "upload-manifest.json"
        manifest_file.write_text(
            json.dumps(
                {
                    "function": "browser_upload_check",
                    "expected_mutant_ids": ["M001"],
                    "tests": {"t0": "t0.py", "t1": "t1.py"},
                }
            ),
            encoding="utf-8",
        )

        httpd = serve(repo, "127.0.0.1", 0)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"

        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1000}, locale="zh-CN")
            page.on("pageerror", lambda exc: CONSOLE_ERRORS.append(str(exc)))
            page.on(
                "console",
                lambda msg: CONSOLE_ERRORS.append(msg.text) if msg.type == "error" else None,
            )

            try:
                page.goto(base + "/#verify", wait_until="networkidle")
                page.set_input_files("#manifestFile", str(manifest_file))
                page.click("#uploadManifestBtn")
                page.wait_for_function(
                    "() => (document.querySelector('#manifestInput')?.value || '').includes('agent_uploads/manifests/')",
                    timeout=10000,
                )
                value = page.input_value("#manifestInput")
                SHOT_DIR.mkdir(parents=True, exist_ok=True)
                shot1 = SHOT_DIR / "12-manifest-upload.png"
                page.screenshot(path=str(shot1), full_page=True)
                record("上传 Manifest 后自动选中", "agent_uploads/manifests/" in value, value, str(shot1.relative_to(ROOT)))

                page.goto(base + "/#runs", wait_until="networkidle")
                page.locator(".run-item", has_text="og_p2_auth").first.click()
                page.wait_for_selector("#repairFileSel", state="attached", timeout=10000)
                page.wait_for_function(
                    "() => document.querySelectorAll('#repairFileSel option').length > 0",
                    timeout=10000,
                )
                options = page.locator("#repairFileSel option").count()
                selected = page.input_value("#repairFileSel")
                record(
                    "授权修复面板加载候选文件",
                    options >= 1 and selected.endswith("S01_M012_repaired_candidate.py"),
                    f"options={options}; selected={selected}",
                )

                page.locator(".run-item", has_text="og_p2_failed").first.click()
                page.wait_for_selector("#retryDiagnoseBtn", timeout=10000)
                retry_text = page.locator("#retryDiagnoseBtn").inner_text()
                shot2 = SHOT_DIR / "13-retry-and-candidates.png"
                page.screenshot(path=str(shot2), full_page=True)
                record("失败任务显示按原配置重试", "重试" in retry_text, retry_text, str(shot2.relative_to(ROOT)))
            except Exception as exc:
                failure_shot = SHOT_DIR / "14-p2-browser-failure.png"
                SHOT_DIR.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(failure_shot), full_page=True)
                record("P2 浏览器流程执行", False, repr(exc), str(failure_shot.relative_to(ROOT)))
            finally:
                browser.close()
                httpd.shutdown()

        result = {
            "ok": all(item["ok"] for item in CHECKS) and not CONSOLE_ERRORS,
            "checks": CHECKS,
            "console_errors": CONSOLE_ERRORS,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        RESULT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"result={RESULT_JSON}")
        return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
