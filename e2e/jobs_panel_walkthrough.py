"""Browser walkthrough for the background jobs panel.

Starts the real dashboard, submits a background diagnosis job from the UI with an
idempotency key, waits for it to settle, checks that the linked acceptance task
and the SSE event list are rendered, then saves a desktop screenshot.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from oracle_guard.agent import web  # noqa: E402

SHOT = ROOT / "docs" / "agent" / "screenshots" / "14-jobs-panel.png"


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
            page = browser.new_page(viewport={"width": 1440, "height": 1100}, locale="zh-CN")
            errors: list[str] = []
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.goto(base, wait_until="domcontentloaded")
            page.click("#tab-jobs")
            page.wait_for_selector("#view-jobs.active", timeout=10000)
            check("jobs_view_opens", page.is_visible("#view-jobs"))

            page.fill("#jobIdem", f"e2e-ui-job-{int(time.time())}")
            page.fill("#jobRequest", "UI 后台验收：确认关键边界仍被检出")
            page.click("button:has-text('后台运行验收')")

            page.wait_for_selector("#jobList .run-item", timeout=20000)
            check("job_listed", page.locator("#jobList .run-item").count() >= 1)

            settled = False
            deadline = time.time() + 300
            while time.time() < deadline:
                body = page.inner_text("#jobDetail")
                if "SUCCEEDED" in body or "FAILED" in body:
                    settled = "SUCCEEDED" in body
                    break
                time.sleep(1.0)
            check("job_settled_succeeded", settled, page.inner_text("#jobDetail")[:120])

            task_link = page.locator("#jobDetail a")
            check("linked_task_visible", task_link.count() == 1, task_link.first.inner_text() if task_link.count() else "")
            time.sleep(2.5)
            event_items = page.locator("#jobEvents li").count()
            check("sse_events_rendered", event_items >= 3, f"items={event_items}")

            page.screenshot(path=str(SHOT), full_page=False)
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
