"""Local-only dashboard HTTP API for OracleGuard Agent.

The dashboard intentionally uses the Python standard library so a reviewer can
start it from the existing virtualenv without installing Node, Docker or a
database. It binds to 127.0.0.1 by default and exposes no public network service.
"""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

from .agent_service import run_diagnosis
from .contracts import ExecutionBudget, TaskStatus
from .diagnosis_agent import ProviderConfigurationError
from .guard_tools import AgentToolError, resolve_within
from .repair_service import apply_authorized_repair
from .report_service import report_filename, render_acceptance_report, render_json_report

TASK_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
DEFAULT_MANIFEST = "results/verification_manifests/S01_natural_list.json"
DEFAULT_REPAIRED_FILE = "fixtures/repairs/S01_M012_repaired_candidate.py"

DASHBOARD_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>OracleGuard Agent 控制台</title>
<style>
:root{
  --bg:#f5f7fb; --panel:#ffffff; --ink:#172033; --muted:#667085; --line:#e4e8f0;
  --brand:#3157ff; --brand-dark:#233fbd; --ok:#067647; --ok-bg:#ecfdf3;
  --warn:#b54708; --warn-bg:#fffaeb; --bad:#b42318; --bad-bg:#fef3f2;
  --info:#175cd3; --info-bg:#eff8ff; --shadow:0 12px 32px rgba(23,32,51,.08);
}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);
  font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
button,input,select,textarea{font:inherit} button{cursor:pointer}
.hero{background:linear-gradient(120deg,#111c44,#263b8f 58%,#3157ff);color:#fff;padding:28px 34px 24px}
.hero h1{margin:0 0 8px;font-size:26px;letter-spacing:.2px}.hero p{margin:0;color:#d7defc;max-width:900px}
.badges{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}.badge{border:1px solid rgba(255,255,255,.24);
  background:rgba(255,255,255,.1);padding:4px 10px;border-radius:999px;font-size:12px}
.layout{display:grid;grid-template-columns:360px 1fr;gap:18px;padding:18px 22px 34px;max-width:1440px;margin:0 auto}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:16px;box-shadow:var(--shadow)}
.panel h2{font-size:16px;margin:0;padding:16px 18px;border-bottom:1px solid var(--line)}
.panel .body{padding:16px 18px}
.stack{display:flex;flex-direction:column;gap:14px}.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
label{display:block;font-weight:650;margin:10px 0 5px}.hint{color:var(--muted);font-size:12px}
input[type=text],select,textarea{width:100%;border:1px solid #cfd6e4;border-radius:10px;padding:9px 10px;background:#fff;color:var(--ink)}
textarea{min-height:64px;resize:vertical}.primary{border:0;background:var(--brand);color:#fff;border-radius:10px;padding:10px 14px;font-weight:700}
.primary:hover{background:var(--brand-dark)}.ghost{border:1px solid var(--line);background:#fff;border-radius:10px;padding:8px 12px;color:var(--ink)}
.primary:disabled,.ghost:disabled{opacity:.55;cursor:not-allowed}
a.ghost{text-decoration:none;display:inline-block}
.run{width:100%;text-align:left;border:1px solid var(--line);background:#fff;border-radius:12px;padding:11px 12px;margin-bottom:9px}
.run.active{border-color:var(--brand);box-shadow:0 0 0 3px rgba(49,87,255,.12)}
.run .id{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:12px;font-weight:700}
.run .meta{display:flex;justify-content:space-between;gap:8px;color:var(--muted);font-size:12px;margin-top:5px}
.pill{display:inline-flex;align-items:center;border-radius:999px;padding:3px 9px;font-size:12px;font-weight:700;white-space:nowrap}
.pill.gray{background:#f2f4f7;color:#475467}.pill.blue{background:var(--info-bg);color:var(--info)}
.pill.green{background:var(--ok-bg);color:var(--ok)}.pill.red{background:var(--bad-bg);color:var(--bad)}
.pill.orange{background:var(--warn-bg);color:var(--warn)}
.cards{display:grid;grid-template-columns:repeat(4,minmax(130px,1fr));gap:12px;margin-bottom:14px}
.metric{border:1px solid var(--line);border-radius:14px;padding:13px 14px;background:#fff}
.metric .k{color:var(--muted);font-size:12px}.metric .v{font-size:22px;font-weight:800;margin-top:3px}
.section{margin-top:16px}.section h3{margin:0 0 9px;font-size:15px}
table{width:100%;border-collapse:collapse;overflow:hidden;border:1px solid var(--line);border-radius:12px}
th,td{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{background:#f8fafc;color:#475467;font-size:12px}tr:last-child td{border-bottom:0}
pre.code{background:#0d1426;color:#dbe6ff;padding:13px;border-radius:12px;overflow:auto;max-height:360px;
  font:12px/1.55 ui-monospace,SFMono-Regular,Consolas,monospace;white-space:pre-wrap;word-break:break-word}
.empty{border:1px dashed #c8d0e2;border-radius:14px;padding:34px;text-align:center;color:var(--muted);background:#fbfcff}
.toast{position:fixed;right:22px;bottom:22px;max-width:520px;border-radius:12px;padding:12px 14px;box-shadow:var(--shadow);display:none}
.toast.err{display:block;background:var(--bad-bg);color:var(--bad);border:1px solid #fda29b}
.toast.ok{display:block;background:var(--ok-bg);color:var(--ok);border:1px solid #73dcb1}
.round{border:1px solid var(--line);border-radius:14px;padding:14px;margin-top:12px;background:#fcfdff}
.round h4{margin:0 0 9px;display:flex;gap:9px;align-items:center;flex-wrap:wrap}
.kv{display:grid;grid-template-columns:130px 1fr;gap:6px 10px;margin:8px 0}.kv .k{color:var(--muted)}
.loading{color:var(--brand);font-weight:700}.muted{color:var(--muted)}.mono{font-family:ui-monospace,Consolas,monospace}
@media(max-width:980px){.layout{grid-template-columns:1fr}.cards{grid-template-columns:repeat(2,1fr)}}
</style>
</head>
<body>
<header class="hero">
  <h1>OracleGuard Agent 控制台</h1>
  <p>确定性变异测试验收内核 + 可审计诊断 + 人工授权修复 + 同一冻结范围复验。模型只负责解释，不能修改 P、T0、变异集或 expected IDs。</p>
  <div class="badges"><span class="badge">本地运行</span><span class="badge">Core 权威判定</span><span class="badge">修复授权留痕</span><span class="badge">无前端构建</span></div>
</header>
<main class="layout">
  <aside class="stack">
    <section class="panel">
      <h2>新建诊断</h2>
      <div class="body">
        <label>验收 Manifest</label>
        <input id="manifest" type="text" value="results/verification_manifests/S01_natural_list.json" />
        <label>解释提供方</label>
        <select id="provider"><option value="deterministic">离线规则（零 Token）</option><option value="deepseek">DeepSeek（需本机 .env）</option></select>
        <label>维护请求（可选）</label>
        <textarea id="request" placeholder="例如：优化列表展示后，确认原有测试检出能力没有丢失。"></textarea>
        <div class="row" style="margin-top:12px"><button class="primary" id="diagnoseBtn">运行诊断</button><span id="runHint" class="hint"></span></div>
      </div>
    </section>
    <section class="panel">
      <h2>任务列表</h2>
      <div class="body" id="runList"><div class="empty">暂无任务</div></div>
    </section>
  </aside>
  <section class="panel">
    <h2>任务详情</h2>
    <div class="body" id="detail"><div class="empty">从左侧选择任务，或点击“运行诊断”。<br/><br/>演示路径：S01 初始 T1 总分上升但丢失 M012，授权恢复两个二元列表用例后复验通过。</div></div>
  </section>
</main>
<div id="toast" class="toast"></div>
<script>
const $=id=>document.getElementById(id);
let runs=[], currentId=null;
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function pct(x){return typeof x==="number"?(x*100).toFixed(1)+"%":"N/A"}
function statusClass(s){if(["REPAIR_VERIFIED","COMPLETED"].includes(s))return "green";if(["REGRESSION","AWAITING_REPAIR_AUTHORIZATION","FAILED","REPAIR_BUDGET_EXHAUSTED"].includes(s))return "red";if(["REPAIR_RUNNING","VERIFYING","ANALYZING_EVIDENCE"].includes(s))return "blue";return "orange"}
function toast(msg,ok=true){const t=$("toast");t.className="toast "+(ok?"ok":"err");t.textContent=msg;setTimeout(()=>t.className="toast",5200)}
async function api(path,options){const r=await fetch(path,{headers:{"Content-Type":"application/json"},...options});const data=await r.json().catch(()=>({}));if(!r.ok)throw new Error(data.error||("HTTP "+r.status));return data}
async function loadRuns(selectId){runs=await api("/api/runs");renderRuns();if(selectId){await selectRun(selectId)}else if(currentId&&runs.some(x=>x.task_id===currentId)){await selectRun(currentId)}else if(runs[0]){await selectRun(runs[0].task_id)}}
function renderRuns(){if(!runs.length){$("runList").innerHTML='<div class="empty">暂无任务</div>';return}
 $("runList").innerHTML=runs.map(x=>`<button class="run ${x.task_id===currentId?"active":""}" onclick="selectRun('${esc(x.task_id)}')">
  <div class="id">${esc(x.task_id)}</div><div class="meta"><span class="pill ${statusClass(x.status)}">${esc(x.status)}</span><span>${esc(x.core_decision||"")}</span></div>
  <div class="meta"><span>Lost: ${(x.lost||[]).join(", ")||"无"}</span><span>${esc((x.created_utc||"").replace("T"," ").slice(0,16))}</span></div></button>`).join("")}
async function selectRun(id){currentId=id;renderRuns();$("detail").innerHTML='<div class="empty"><span class="loading">正在读取证据…</span></div>';
 try{const d=await api("/api/runs/"+encodeURIComponent(id));renderDetail(d)}catch(e){$("detail").innerHTML='<div class="empty">读取失败：'+esc(e.message)+"</div>"}}
function metric(k,v){return `<div class="metric"><div class="k">${k}</div><div class="v">${v}</div></div>`}
function evidenceTable(items){if(!items||!items.length)return '<p class="muted">没有展开的 Lost 证据。</p>';
 return `<table><thead><tr><th>Mutant</th><th>T0</th><th>T1</th><th>原始失败证据</th></tr></thead><tbody>${items.map(e=>`<tr>
 <td class="mono">${esc(e.mutant_id)}</td><td>${esc(e.t0_status)}<br><span class="hint">${e.t0_tests??"-"} tests / ${e.t0_failures??"-"} fail</span></td>
 <td>${esc(e.t1_status)}<br><span class="hint">${e.t1_tests??"-"} tests / ${e.t1_failures??"-"} fail</span></td>
 <td><pre class="code">${esc((e.t0_failure_evidence||[]).concat(e.t1_failure_evidence||[]).slice(0,4).join("\n"))}</pre></td></tr>`).join("")}</tbody></table>`}
function roundHtml(r){const x=r.result||{};return `<div class="round"><h4>第 ${esc(r.round)} 轮 <span class="pill ${statusClass(x.status)}">${esc(x.status||"")}</span>
 <span class="pill ${x.core_exit_code===0?"green":"red"}">exit ${esc(x.core_exit_code??"-")}</span></h4>
 <div class="kv"><div class="k">Core 决策</div><div>${esc(x.core_decision||"-")}</div><div class="k">Lost</div><div>${esc((x.lost||[]).join(", ")||"无")}</div>
 <div class="k">Gained</div><div>${esc((x.gained||[]).join(", ")||"无")}</div><div class="k">授权人</div><div>${esc(x.authorized_by||"-")}</div></div>
 ${r.summary?`<pre class="code">${esc(r.summary)}</pre>`:""}
 <details><summary>查看修复 diff</summary><pre class="code">${esc(r.diff||"")}</pre></details>
 <details><summary>查看授权 JSON</summary><pre class="code">${esc(JSON.stringify(r.authorization||{},null,2))}</pre></details></div>`}
function renderDetail(d){const t=d.task||{},g=d.diagnosis||{},score=g.mutation_score||{};const canRepair=t.status==="AWAITING_REPAIR_AUTHORIZATION"&&(g.lost||[]).includes("M012");
 $("detail").innerHTML=`
 <div class="row"><div><h2 style="border:0;padding:0">${esc(t.task_id)}</h2><div class="hint">${esc(t.request||"未填写维护请求")}</div></div>
 <span class="pill ${statusClass(t.status)}">${esc(t.status)}</span><span class="pill gray">${esc(t.provider)}</span></div>
 <div class="row" style="margin-top:10px">
   <a class="ghost" href="/api/runs/${encodeURIComponent(t.task_id)}/report?format=md">导出 Markdown 报告</a>
   <a class="ghost" href="/api/runs/${encodeURIComponent(t.task_id)}/report?format=json">导出 JSON 证据</a>
 </div>
 <div class="cards" style="margin-top:14px">${metric("T0 分数",pct(score.t0))}${metric("当前 T1 分数",pct(score.t1))}${metric("Lost",(g.lost||[]).length)}${metric("Gained",(g.gained||[]).length)}</div>
 <div class="row"><span class="pill red">Lost: ${esc((g.lost||[]).join(", ")||"无")}</span><span class="pill green">Gained: ${esc((g.gained||[]).join(", ")||"无")}</span><span class="pill blue">Retained: ${esc((g.retained||[]).join(", ")||"无")}</span></div>
 <div class="section"><h3>Agent 解释</h3><pre class="code">${esc(g.explanation?g.explanation.summary:"诊断尚未生成")}</pre>
 ${g.explanation&&g.explanation.repair_steps&&g.explanation.repair_steps.length?`<ol>${g.explanation.repair_steps.map(s=>`<li>${esc(s)}</li>`).join("")}</ol>`:""}</div>
 <div class="section"><h3>Lost 证据</h3>${evidenceTable(g.evidence)}</div>
 ${canRepair?`<div class="section round"><h3>授权修复（内置 S01 M012 候选）</h3>
   <p class="hint">将恢复两个二元列表参数用例，并保留 M006–M009 新增场景。原始 T1、P、T0、变异集和 expected IDs 不被改写。</p>
   <label>授权人</label><input id="authBy" type="text" value="web-local-user" />
   <label>授权说明</label><input id="authNote" type="text" value="通过本地控制台授权恢复 M012 对应测试覆盖" />
   <div class="row" style="margin-top:12px"><button class="primary" id="repairBtn" onclick="repairRun('${esc(t.task_id)}')">授权并复跑</button><span class="hint">真实执行约 40–60 秒</span></div></div>`:""}
 ${d.rounds&&d.rounds.length?`<div class="section"><h3>修复轮次</h3>${d.rounds.map(roundHtml).join("")}</div>`:""}
 ${d.repair_task_markdown?`<div class="section"><h3>修复工单</h3><pre class="code">${esc(d.repair_task_markdown)}</pre></div>`:""}`}
async function diagnose(){const btn=$("diagnoseBtn");btn.disabled=true;$("runHint").textContent="Core 正在真实执行，约 1 分钟…";
 try{const s=await api("/api/diagnose",{method:"POST",body:JSON.stringify({manifest:$("manifest").value,provider:$("provider").value,request:$("request").value})});
 toast("诊断完成："+s.status);currentId=s.task_id;await loadRuns(s.task_id)}catch(e){toast(e.message,false)}finally{btn.disabled=false;$("runHint").textContent=""}}
async function repairRun(id){const btn=$("repairBtn");btn.disabled=true;btn.textContent="复跑中，请稍候…";
 try{const r=await api(`/api/runs/${encodeURIComponent(id)}/repair`,{method:"POST",body:JSON.stringify({authorized_by:$("authBy").value,authorization_note:$("authNote").value,authorize:true})});
 toast("修复复验完成："+r.status);await loadRuns(id)}catch(e){toast(e.message,false);btn.disabled=false;btn.textContent="授权并复跑"}}
$("diagnoseBtn").onclick=diagnose;loadRuns().catch(e=>toast(e.message,false));
</script>
</body></html>
"""


class HttpError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _runs_root(repo: Path) -> Path:
    return resolve_within(repo, "agent_runs")


def _task_dir(repo: Path, task_id: str) -> Path:
    if not TASK_ID_RE.fullmatch(task_id):
        raise HttpError(400, "invalid task id")
    root = _runs_root(repo)
    path = (root / task_id).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_dir():
        raise HttpError(404, f"task not found: {task_id}")
    return path


def _run_summary(task_dir: Path) -> dict[str, Any] | None:
    task_path = task_dir / "task.json"
    if not task_path.is_file():
        return None
    task = _read_json(task_path)
    diagnosis_path = task_dir / "diagnosis.json"
    diagnosis = _read_json(diagnosis_path) if diagnosis_path.is_file() else {}
    return {
        "task_id": task.get("task_id", task_dir.name),
        "status": task.get("status"),
        "provider": task.get("provider"),
        "core_decision": task.get("core_decision"),
        "core_exit_code": task.get("core_exit_code"),
        "created_utc": task.get("created_utc"),
        "repair_round": task.get("repair_round", 0),
        "lost": diagnosis.get("lost", []),
        "mutation_score": diagnosis.get("mutation_score", {}),
    }


def _rounds(task_dir: Path) -> list[dict[str, Any]]:
    repair_root = task_dir / "repairs"
    if not repair_root.is_dir():
        return []
    items = []
    for directory in sorted(repair_root.glob("round_*")):
        result_path = directory / "repair_result.json"
        authorization_path = directory / "authorization.json"
        items.append(
            {
                "round": directory.name.replace("round_", ""),
                "result": _read_json(result_path) if result_path.is_file() else None,
                "authorization": _read_json(authorization_path) if authorization_path.is_file() else None,
                "summary": _read_text(directory / "repair_summary.md"),
                "diff": _read_text(directory / "repair.diff"),
            }
        )
    return items


def get_run_detail(repo: Path, task_id: str) -> dict[str, Any]:
    task_dir = _task_dir(repo, task_id)
    task_path = task_dir / "task.json"
    if not task_path.is_file():
        raise HttpError(404, "task.json missing")
    events = []
    events_path = task_dir / "events.jsonl"
    if events_path.is_file():
        for line in events_path.read_text(encoding="utf-8").splitlines()[-30:]:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return {
        "task": _read_json(task_path),
        "diagnosis": _read_json(task_dir / "diagnosis.json") if (task_dir / "diagnosis.json").is_file() else None,
        "repair_task_markdown": _read_text(task_dir / "repair_task.md"),
        "summary_markdown": _read_text(task_dir / "summary.md"),
        "rounds": _rounds(task_dir),
        "events": events,
    }


def list_runs(repo: Path) -> list[dict[str, Any]]:
    root = _runs_root(repo)
    if not root.is_dir():
        return []
    summaries = [item for path in root.iterdir() if path.is_dir() and (item := _run_summary(path))]
    return sorted(summaries, key=lambda x: x.get("task_id", ""), reverse=True)


def diagnose(repo: Path, body: dict[str, Any]) -> dict[str, Any]:
    manifest = str(body.get("manifest") or DEFAULT_MANIFEST)
    provider = str(body.get("provider") or "deterministic")
    request = str(body.get("request") or "")
    timeout = int(body.get("timeout_s") or 300)
    state = run_diagnosis(
        repo_root=repo,
        manifest_path=manifest,
        request=request,
        provider=provider,
        budget=ExecutionBudget(verify_timeout_s=timeout),
    )
    return state.model_dump(mode="json")


def repair(repo: Path, task_id: str, body: dict[str, Any]) -> dict[str, Any]:
    task_dir = _task_dir(repo, task_id)
    if body.get("authorize") is not True:
        raise HttpError(400, "authorize must be true")
    authorized_by = str(body.get("authorized_by") or "").strip()
    if not authorized_by:
        raise HttpError(400, "authorized_by is required")
    repaired_file = str(body.get("repaired_file") or DEFAULT_REPAIRED_FILE)
    result = apply_authorized_repair(
        repo_root=repo,
        task_dir=task_dir,
        repaired_file=repaired_file,
        authorized_by=authorized_by,
        authorization_note=str(body.get("authorization_note") or ""),
        authorize=True,
        timeout_s=int(body.get("timeout_s") or 300),
    )
    return result.model_dump(mode="json")


def make_handler(repo: Path):
    class DashboardHandler(BaseHTTPRequestHandler):
        server_version = "OracleGuardAgent/0.3"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_html(self, html: str) -> None:
            raw = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_download(self, filename: str, content: str, content_type: str) -> None:
            raw = content.encode("utf-8")
            encoded_name = quote(filename)
            self.send_response(200)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header(
                "Content-Disposition",
                f"attachment; filename=\"{filename}\"; filename*=UTF-8''{encoded_name}",
            )
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _check_loopback_host(self) -> None:
            host = self.headers.get("Host", "")
            hostname = urlparse("http://" + host).hostname
            if hostname not in {"127.0.0.1", "localhost", "::1"}:
                raise HttpError(403, "only loopback Host headers are allowed")

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            if length > 1_000_000:
                raise HttpError(413, "request body too large")
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise HttpError(400, f"invalid JSON: {exc}") from exc
            if not isinstance(data, dict):
                raise HttpError(400, "JSON object required")
            return data

        def do_GET(self) -> None:  # noqa: N802
            try:
                self._check_loopback_host()
                parsed = urlparse(self.path)
                path = parsed.path
                if path == "/":
                    self._send_html(DASHBOARD_HTML)
                elif path == "/api/health":
                    self._send_json(200, {"ok": True, "service": "oracle-guard-agent"})
                elif path == "/api/runs":
                    self._send_json(200, list_runs(repo))
                elif report_match := re.fullmatch(
                    r"/api/runs/([A-Za-z0-9_-]+)/report", path
                ):
                    report_format = parse_qs(parsed.query).get("format", ["md"])[0]
                    if report_format not in {"md", "json"}:
                        raise HttpError(400, "format must be md or json")
                    task_id = report_match.group(1)
                    detail = get_run_detail(repo, task_id)
                    filename = report_filename(task_id, report_format)
                    if report_format == "json":
                        self._send_download(
                            filename,
                            render_json_report(detail),
                            "application/json",
                        )
                    else:
                        self._send_download(
                            filename,
                            render_acceptance_report(detail),
                            "text/markdown",
                        )
                elif match := re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)", path):
                    self._send_json(200, get_run_detail(repo, match.group(1)))
                else:
                    self._send_json(404, {"error": "not found"})
            except HttpError as exc:
                self._send_json(exc.status, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - local API boundary
                self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})

        def do_POST(self) -> None:  # noqa: N802
            try:
                self._check_loopback_host()
                path = urlparse(self.path).path
                body = self._body()
                if path == "/api/diagnose":
                    self._send_json(200, diagnose(repo, body))
                elif match := re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)/repair", path):
                    self._send_json(200, repair(repo, match.group(1), body))
                else:
                    self._send_json(404, {"error": "not found"})
            except HttpError as exc:
                self._send_json(exc.status, {"error": str(exc)})
            except (AgentToolError, ProviderConfigurationError) as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - local API boundary
                self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})

    return DashboardHandler


def serve(repo_root: str | Path, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    repo = Path(repo_root).resolve()
    httpd = ThreadingHTTPServer((host, port), make_handler(repo))
    return httpd
