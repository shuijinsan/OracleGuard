"""Browser walkthrough for the Agent evaluation workbench.

Starts the real dashboard, opens the "Agent 评测" tab, runs the shipped offline
evaluation suite from the UI, checks that the metric cards and case table are
rendered from a real HTTP response, then saves a desktop screenshot.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from oracle_guard.agent import web  # noqa: E402

SHOT = ROOT / "docs" / "agent" / "screenshots" / "15-eval-workbench.png"


def main() -> int:
    httpd = web.serve(ROOT, host="127.0.0.1", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address
    base = f"http://{host}:{port}"
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1200}, locale="zh-CN")
            errors: list[str] = []
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.goto(base, wait_until="domcontentloaded")
            page.click("#tab-eval")
            page.wait_for_selector("#view-eval.active", timeout=10000)
            check("eval_view_opens", page.is_visible("#view-eval"))

            page.wait_for_function(
                "() => document.querySelectorAll('#evalSuite option').length >= 1",
                timeout=10000,
            )
            suite_text = page.inner_text("#evalSuite")
            check("suite_listed", "agent_behavior_cases.json" in suite_text, suite_text.strip())

            page.click("#runEvalBtn")
            page.wait_for_function(
                "() => (document.querySelector('#evalVerdict')?.textContent || '').includes('结果：')",
                timeout=20000,
            )
            verdict = page.inner_text("#evalVerdict")
            check("eval_completed", "全部通过" in verdict, verdict[:90])

            metrics = page.inner_text("#evalMetrics")
            check("metrics_rendered", "15/15" in metrics and "6/6" in metrics, metrics.replace("\n", " ")[:120])

            rows = page.locator("#evalCases tbody tr").count()
            failures = page.locator("#evalCases .pill.red").count()
            check("case_table_rendered", rows >= 21, f"rows={rows}")
            check("no_case_failures", failures == 0, f"red={failures}")

            page.screenshot(path=str(SHOT), full_page=True)
            check("screenshot_saved", SHOT.is_file(), str(SHOT))
            check("no_console_errors", not errors, "; ".join(errors[:2]))
            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)

    passed = sum(1 for _, ok, _ in checks if ok)
    print(f"\n{passed}/{len(checks)} checks passed")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
