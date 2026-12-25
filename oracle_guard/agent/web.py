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
from .matrix_service import get_matrix_evidence, task_matrices
from .repair_service import apply_authorized_repair
from .report_service import report_filename, render_acceptance_report, render_json_report
from ..integrity import verify_verification_manifest
from ..preflight import runtime_preflight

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
.matrix-tabs,.filters{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}
.filter-btn,.tab-btn{border:1px solid var(--line);background:#fff;border-radius:999px;padding:6px 11px;font-size:12px;color:var(--muted)}
.filter-btn.active,.tab-btn.active{border-color:var(--brand);background:var(--info-bg);color:var(--info);font-weight:800}
.matrix-search{max-width:260px;padding:7px 10px}
.mutant-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px;margin-top:10px}
.mutant-card{text-align:left;border:1px solid var(--line);border-radius:13px;padding:11px;background:#fff;color:var(--ink)}
.mutant-card:hover{border-color:var(--brand);box-shadow:0 0 0 3px rgba(49,87,255,.10)}
.mutant-card.LOST{border-color:#fda29b;background:var(--bad-bg)}
.mutant-card.GAINED{border-color:#73dcb1;background:var(--ok-bg)}
.mutant-card.RETAINED{border-color:#b2ccff;background:var(--info-bg)}
.mutant-card.SURVIVED_BOTH{border-color:#fedf89;background:var(--warn-bg)}
.mutant-card.INVALID{border-color:#d0d5dd;background:#f2f4f7}
.mutant-card .top{display:flex;justify-content:space-between;gap:8px;align-items:center;margin-bottom:5px}
.mutant-card .desc{font-size:12px;color:#344054;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.mutant-card .states{font-size:12px;color:var(--muted);margin-top:7px;font-family:ui-monospace,Consolas,monospace}
.evidence-pop{margin-top:12px;border:1px solid var(--line);border-radius:14px;padding:13px;background:#fcfdff}
@media(max-width:980px){.layout{grid-template-columns:1fr}.cards{grid-template-columns:repeat(2,1fr)}}
</style>
</head>
<body>
<header class="hero">
  <h1>OracleGuard Agent 控制台</h1>
  <p>确定性变异测试内核负责判定，Agent 负责解释与编排，修复由人工授权并回到同一冻结范围复验。P、T0、变异集和 expected IDs 全程锁定。</p>
  <div class="badges"><span class="badge">本地运行</span><span class="badge">Core 权威判定</span><span class="badge">修复授权留痕</span><span class="badge">标准库单页</span></div>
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
        <textarea id="request" placeholder="例如：优化列表展示后，确认原有测试的检出能力保持完整。"></textarea>
        <div class="row" style="margin-top:12px">
          <button class="primary" id="diagnoseBtn">运行诊断</button>
          <button class="ghost" id="preflightBtn">哈希校验</button>
          <button class="ghost" id="runtimePreflightBtn">基线试跑</button>
          <span id="runHint" class="hint"></span>
        </div>
        <div id="preflightHint" class="hint" style="margin-top:8px"></div>
        <div id="runtimePreflightHint" class="hint" style="margin-top:8px"></div>
      </div>
    </section>
    <section class="panel">
      <h2>任务列表</h2>
      <div class="body" id="runList"><div class="empty">任务会显示在这里，先运行一次诊断。</div></div>
    </section>
  </aside>
  <section class="panel">
    <h2>任务详情</h2>
    <div class="body" id="detail"><div class="empty">在左侧点选任务即可查看详情，或直接点“运行诊断”新建一次。<br/><br/>推荐路径：先看 S01 的初始结论（T1 总分升到 90.9%，同时 M012 检出丢失），再授权修复，复验恢复检出。</div></div>
  </section>
</main>
<div id="toast" class="toast"></div>
<script>
const $=id=>document.getElementById(id);
let runs=[], currentId=null, detailData=null;
let matrixState={key:"initial",filter:"ALL",q:""};
const CATEGORY_META={
 LOST:{label:"检出丢失",cls:"red"}, GAINED:{label:"新增检出",cls:"green"},
 RETAINED:{label:"持续检出",cls:"blue"}, SURVIVED_BOTH:{label:"持续存活",cls:"orange"},
 INVALID:{label:"执行异常",cls:"gray"}
};
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function prettyValue(v){if(v==null||v==="")return "-";if(typeof v==="string")return v;return JSON.stringify(v)}
function pct(x){return typeof x==="number"?(x*100).toFixed(1)+"%":"N/A"}
function statusClass(s){if(["REPAIR_VERIFIED","COMPLETED"].includes(s))return "green";if(["REGRESSION","AWAITING_REPAIR_AUTHORIZATION","FAILED","REPAIR_BUDGET_EXHAUSTED"].includes(s))return "red";if(["REPAIR_RUNNING","VERIFYING","ANALYZING_EVIDENCE"].includes(s))return "blue";return "orange"}
function toast(msg,ok=true){const t=$("toast");t.className="toast "+(ok?"ok":"err");t.textContent=msg;setTimeout(()=>t.className="toast",5200)}
async function api(path,options){const r=await fetch(path,{headers:{"Content-Type":"application/json"},...options});const data=await r.json().catch(()=>({}));if(!r.ok)throw new Error(data.error||("HTTP "+r.status));return data}
async function loadRuns(selectId){runs=await api("/api/runs");renderRuns();if(selectId){await selectRun(selectId)}else if(currentId&&runs.some(x=>x.task_id===currentId)){await selectRun(currentId)}else if(runs[0]){await selectRun(runs[0].task_id)}}
function renderRuns(){if(!runs.length){$("runList").innerHTML='<div class="empty">任务会显示在这里，先运行一次诊断。</div>';return}
 $("runList").innerHTML=runs.map(x=>`<button class="run ${x.task_id===currentId?"active":""}" onclick="selectRun('${esc(x.task_id)}')">
  <div class="id">${esc(x.task_id)}</div><div class="meta"><span class="pill ${statusClass(x.status)}">${esc(x.status)}</span><span>${esc(x.core_decision||"")}</span></div>
  <div class="meta"><span>Lost: ${(x.lost||[]).join(", ")||"—"}</span><span>${esc((x.created_utc||"").replace("T"," ").slice(0,16))}</span></div></button>`).join("")}
async function selectRun(id){currentId=id;renderRuns();$("detail").innerHTML='<div class="empty"><span class="loading">正在读取证据…</span></div>';
 try{const d=await api("/api/runs/"+encodeURIComponent(id));renderDetail(d)}catch(e){$("detail").innerHTML='<div class="empty">任务详情读取中断，请重试：'+esc(e.message)+"</div>"}}
function metric(k,v){return `<div class="metric"><div class="k">${k}</div><div class="v">${v}</div></div>`}
function evidenceTable(items){if(!items||!items.length)return '<p class="muted">在下方矩阵点选任意丢失样本，这里会展开它的原始断言。</p>';
 return `<table><thead><tr><th>Mutant</th><th>T0</th><th>T1</th><th>原始断言证据</th></tr></thead><tbody>${items.map(e=>`<tr>
 <td class="mono">${esc(e.mutant_id)}</td><td>${esc(e.t0_status)}<br><span class="hint">${e.t0_tests??"-"} tests / ${e.t0_failures??"-"} fail</span></td>
 <td>${esc(e.t1_status)}<br><span class="hint">${e.t1_tests??"-"} tests / ${e.t1_failures??"-"} fail</span></td>
 <td><pre class="code">${esc((e.t0_failure_evidence||[]).concat(e.t1_failure_evidence||[]).slice(0,4).join("\n"))}</pre></td></tr>`).join("")}</tbody></table>`}
function roundHtml(r){const x=r.result||{};const logs=r.logs||{};
 const logBlocks=[["超时日志",logs.timeout],["stderr",logs.stderr],["stdout",logs.stdout]].filter(([,v])=>v&&v.trim())
  .map(([label,v])=>`<details><summary>${label}</summary><pre class="code">${esc(v)}</pre></details>`).join("");
 return `<div class="round"><h4>第 ${esc(r.round)} 轮 <span class="pill ${statusClass(x.status)}">${esc(x.status||"")}</span>
 <span class="pill ${x.core_exit_code===0?"green":"red"}">exit ${esc(x.core_exit_code??"-")}</span></h4>
 <div class="kv"><div class="k">Core 决策</div><div>${esc(x.core_decision||"-")}</div><div class="k">Lost</div><div>${esc((x.lost||[]).join(", ")||"—")}</div>
 <div class="k">Gained</div><div>${esc((x.gained||[]).join(", ")||"—")}</div><div class="k">授权人</div><div>${esc(x.authorized_by||"-")}</div></div>
 ${x.error?`<pre class="code">${esc(x.error)}</pre>`:""}
 ${x.reason?`<p class="hint">${esc(x.reason)}</p>`:""}
 ${excludedHtml(x.excluded||{})}
 ${r.summary?`<pre class="code">${esc(r.summary)}</pre>`:""}
 ${logBlocks}
 <details><summary>查看修复 diff</summary><pre class="code">${esc(r.diff||"")}</pre></details>
 <details><summary>查看授权 JSON</summary><pre class="code">${esc(JSON.stringify(r.authorization||{},null,2))}</pre></details></div>`}
function currentMatrix(){const ms=detailData?.matrices||[];return ms.find(x=>x.key===matrixState.key)||ms[0]||null}
function matrixTabsHtml(ms){if(ms.length<=1)return "";return `<div class="matrix-tabs">${ms.map(m=>`<button class="tab-btn ${m.key===matrixState.key?"active":""}" onclick="selectMatrix('${esc(m.key)}')">${esc(m.label)}</button>`).join("")}</div>`}
function matrixSectionHtml(d){
 const ms=d.matrices||[]; if(!ms.length)return "";
 if(!ms.some(m=>m.key===matrixState.key))matrixState.key=ms[0].key;
 const m=ms.find(x=>x.key===matrixState.key)||ms[0];
 const filters=[["ALL","全部"],["LOST","丢失"],["GAINED","新增"],["RETAINED","保留"],["SURVIVED_BOTH","存活"],["INVALID","异常"]];
 return `<div class="section"><h3>冻结样本检出对比矩阵（T0 对比 T1）</h3>
  <p class="hint">KILLED 表示测试抓到了这个错误版本，SURVIVED 表示错误版本通过全部断言。新增检出单独记录；原有检出丢失会独立成项并阻止验收。</p>
  ${matrixTabsHtml(ms)}
  <div class="filters">${filters.map(([k,label])=>`<button class="filter-btn ${matrixState.filter===k?"active":""}" onclick="setMatrixFilter('${k}')">${label} ${k==="ALL"?m.items.length:(m.counts[k]||0)}</button>`).join("")}
   <input class="matrix-search" placeholder="搜索 ID、功能或错误描述" value="${esc(matrixState.q)}" oninput="matrixState.q=this.value;renderMatrixGrid()"/>
  </div>
  <div id="matrixGrid" class="mutant-grid"></div><div id="matrixEvidence"></div></div>`;
}
function selectMatrix(key){matrixState.key=key;matrixState.filter="ALL";matrixState.q="";$("detail").innerHTML=renderDetail(detailData);renderMatrixGrid()}
function setMatrixFilter(key){matrixState.filter=key;renderMatrixGrid()}
function renderMatrixGrid(){
 const m=currentMatrix(), grid=$("matrixGrid"); if(!m||!grid)return;
 const q=matrixState.q.trim().toLowerCase();
 const items=m.items.filter(x=>{
  if(matrixState.filter!=="ALL"&&x.category!==matrixState.filter)return false;
  if(!q)return true;
  return [x.mutant_id,x.function,x.fault_description,x.t0_status,x.t1_status].join(" ").toLowerCase().includes(q);
 });
 if(!items.length){grid.innerHTML='<div class="empty">当前筛选下样本为空，切回“全部”或清空搜索关键词即可看到 11 个样本。</div>';return}
 grid.innerHTML=items.map(x=>{const meta=CATEGORY_META[x.category]||{label:x.category,cls:"gray"};
  return `<button class="mutant-card ${esc(x.category)}" onclick="loadMatrixEvidence('${esc(m.key)}','${esc(x.mutant_id)}')">
   <div class="top"><span class="mono">${esc(x.mutant_id)}</span><span class="pill ${meta.cls}">${meta.label}</span></div>
   <div class="desc">${esc(x.fault_description||"通俗描述待补充")}</div>
   <div class="states">T0 ${esc(x.t0_status||"待补")} → T1 ${esc(x.t1_status||"待补")}</div>
  </button>`}).join("");
}
async function loadMatrixEvidence(source,id){
 const panel=$("matrixEvidence"); panel.innerHTML='<div class="evidence-pop"><span class="loading">正在读取 '+esc(id)+' 原始证据…</span></div>';
 try{
  const e=await api(`/api/runs/${encodeURIComponent(currentId)}/evidence/${encodeURIComponent(id)}?matrix=${encodeURIComponent(source)}`);
  const witness=(currentMatrix()?.items||[]).find(x=>x.mutant_id===id)||{};
  const t0=(e.t0_failure_evidence||[]).slice(0,3).join("\n"),t1=(e.t1_failure_evidence||[]).slice(0,3).join("\n");
  panel.innerHTML=`<div class="evidence-pop"><h4>${esc(id)} 测试证据</h4>
   <div class="kv">
     <div class="k">错误说明</div><div>${esc(witness.fault_description||"-")}</div>
     <div class="k">触发输入</div><div>${esc(prettyValue(witness.witness_input))}</div>
     <div class="k">正确行为</div><div>${esc(prettyValue(witness.expected_original))}</div>
     <div class="k">错误版本行为</div><div>${esc(prettyValue(witness.expected_mutant))}</div>
   </div>
   <div class="kv"><div class="k">T0</div><div>${esc(e.t0_status)}；${esc(e.t0_tests??"-")} tests，${esc(e.t0_failures??"-")} failures</div>
   <div class="k">T1</div><div>${esc(e.t1_status)}；${esc(e.t1_tests??"-")} tests，${esc(e.t1_failures??"-")} failures</div></div>
   ${t0?`<pre class="code">${esc(t0)}</pre>`:'<p class="hint">T0 断言全部通过，这里显示测试计数。</p>'}
   ${t1?`<pre class="code">${esc(t1)}</pre>`:'<p class="hint">T1 断言全部通过；状态为 SURVIVED 时，说明新测试放过了这个错误版本。</p>'}
   ${(e.t0_junit_error||e.t1_junit_error)?`<div class="kv"><div class="k">XML 证据异常</div><div>${esc([e.t0_junit_error,e.t1_junit_error].filter(Boolean).join("；"))}</div></div>`:""}
  </div>`;
 }catch(err){panel.innerHTML='<div class="evidence-pop">证据读取中断，请重试：'+esc(err.message)+"</div>"}
}
function formatInvalidItem(x){return typeof x==="string"?x:`${x.id||"待识别样本"}（${x.status||"状态待补"}）`}
function excludedHtml(excluded){
 const groups=[["t0_invalid","T0 异常"],["t1_invalid","T1 异常"],["missing_in_either","结果缺失"],["extra_ids","额外 ID"]];
 const blocks=groups.map(([key,label])=>{const items=excluded?.[key]||[];return items.length?`<div class="kv"><div class="k">${label}</div><div>${esc(items.map(formatInvalidItem).join("，"))}</div></div>`:""}).join("");
 return blocks?`<details><summary>查看待核对样本明细</summary>${blocks}</details>`:"";
}
function attentionHtml(d){
 const t=d.task||{},c=d.core_result||{},g=d.diagnosis||{};
 if(t.status==="FAILED")return "";
 const excluded=g.excluded&&Object.keys(g.excluded).length?g.excluded:(c.excluded||{});
 const invalidCount=["t0_invalid","t1_invalid","missing_in_either"].reduce((n,k)=>n+(excluded[k]||[]).length,0);
 const show=t.status==="NEEDS_HUMAN"||t.core_decision==="INCONCLUSIVE"||c.decision==="INCONCLUSIVE"||invalidCount>0||c.reason==="baseline_preflight";
 if(!show)return "";
 const preflight=c.preflight||{};
 const pfBlock=Object.entries(preflight).map(([side,p])=>`<div class="kv"><div class="k">${side.toUpperCase()} 基线预检</div><div>${esc(p.status||"-")}；tests=${esc(p.tests??"-")}，failures=${esc(p.failures??"-")}，errors=${esc(p.errors??"-")}，exit=${esc(p.exit_code??"-")}</div></div>`).join("");
 const failures=(c.failures||[]).map(x=>`<div>${esc(x)}</div>`).join("");
 return `<div class="section round" style="border-color:#fedf89;background:var(--warn-bg)">
  <h3>证据待补齐，Core 结论暂缓</h3>
  <p>${esc(c.reason||g.explanation?.summary||"执行异常、超时、XML 损坏、结果缺失或样本集合出现差异时，样本单独列入待核对区，等待人工确认。")}</p>
  ${failures?`<pre class="code">${failures}</pre>`:""}
  ${pfBlock}
  ${excludedHtml(excluded)}
  <p class="hint">核对基线测试、Manifest 绑定或执行环境后，用同一冻结范围复跑；复跑给出明确结论再继续验收。</p>
 </div>`;
}
function failureHtml(d){
 const t=d.task||{}; if(t.status!=="FAILED"&&!t.error)return "";
 const logs=d.core_logs||{};
 const logBlocks=[["超时日志",logs.timeout],["stderr",logs.stderr],["stdout",logs.stdout]]
  .filter(([,v])=>v&&v.trim())
  .map(([label,v])=>`<details><summary>${label}</summary><pre class="code">${esc(v)}</pre></details>`).join("");
 const events=(d.events||[]).slice(-8).reverse().map(e=>`<div><span class="mono">${esc(e.event||e.type||"event")}</span> <span class="hint">${esc(JSON.stringify(e).slice(0,300))}</span></div>`).join("");
 return `<div class="section round" style="border-color:#fda29b;background:var(--bad-bg)">
  <h3>执行中断，请人工检查</h3>
  <pre class="code">${esc(t.error||"任务状态 FAILED，具体错误见任务目录日志。")}</pre>
  <p class="hint">证据目录：<span class="mono">${esc(t.task_dir||"")}</span>；Core 输出和事件已保存在任务目录，内容保持原始记录。</p>
  ${logBlocks}
  ${events?`<details><summary>最近事件</summary>${events}</details>`:""}
 </div>`;
}
function renderDetail(d){detailData=d;const t=d.task||{},g=d.diagnosis||{},score=g.mutation_score||{};const canRepair=t.status==="AWAITING_REPAIR_AUTHORIZATION"&&(g.lost||[]).includes("M012");
 $("detail").innerHTML=`
 <div class="row"><div><h2 style="border:0;padding:0">${esc(t.task_id)}</h2><div class="hint">${esc(t.request||"维护请求留空，按默认说明执行")}</div></div>
 <span class="pill ${statusClass(t.status)}">${esc(t.status)}</span><span class="pill gray">${esc(t.provider)}</span></div>
 <div class="row" style="margin-top:10px">
   <a class="ghost" href="/api/runs/${encodeURIComponent(t.task_id)}/report?format=md">导出 Markdown 报告</a>
   <a class="ghost" href="/api/runs/${encodeURIComponent(t.task_id)}/report?format=json">导出 JSON 证据</a>
 </div>
 ${failureHtml(d)}
 ${attentionHtml(d)}
 <div class="cards" style="margin-top:14px">${metric("原测试分数 T0",pct(score.t0))}${metric("新测试分数 T1",pct(score.t1))}${metric("丢失检出 Lost",(g.lost||[]).length)}${metric("新增检出 Gained",(g.gained||[]).length)}</div>
 <div class="row"><span class="pill red">Lost: ${esc((g.lost||[]).join(", ")||"—")}</span><span class="pill green">Gained: ${esc((g.gained||[]).join(", ")||"—")}</span><span class="pill blue">Retained: ${esc((g.retained||[]).join(", ")||"—")}</span></div>
 ${matrixSectionHtml(d)}
 <div class="section"><h3>Agent 解释</h3><pre class="code">${esc(g.explanation?g.explanation.summary:"诊断生成中，请稍候…")}</pre>
 ${g.explanation&&g.explanation.repair_steps&&g.explanation.repair_steps.length?`<ol>${g.explanation.repair_steps.map(s=>`<li>${esc(s)}</li>`).join("")}</ol>`:""}</div>
 <div class="section"><h3>丢失样本证据</h3>${evidenceTable(g.evidence)}</div>
 ${canRepair?`<div class="section round"><h3>授权修复（内置 S01 M012 候选）</h3>
   <p class="hint">将恢复两个二元列表参数用例，并保留 M006–M009 新增场景。原始 T1、P、T0、变异集和 expected IDs 全程锁定。</p>
   <label>授权人</label><input id="authBy" type="text" value="web-local-user" />
   <label>授权说明</label><input id="authNote" type="text" value="通过本地控制台授权恢复 M012 对应测试覆盖" />
   <div class="row" style="margin-top:12px"><button class="primary" id="repairBtn" onclick="repairRun('${esc(t.task_id)}')">授权并复跑</button><span class="hint">真实执行约 40–60 秒</span></div></div>`:""}
 ${d.rounds&&d.rounds.length?`<div class="section"><h3>修复轮次</h3>${d.rounds.map(roundHtml).join("")}</div>`:""}
 ${d.repair_task_markdown?`<div class="section"><h3>修复工单</h3><pre class="code">${esc(d.repair_task_markdown)}</pre></div>`:""}`;
 renderMatrixGrid();
}
async function preflight(){const btn=$("preflightBtn"),hint=$("preflightHint");btn.disabled=true;hint.style.color="var(--muted)";hint.textContent="正在校验路径、哈希和冻结样本…";
 try{const r=await api("/api/preflight",{method:"POST",body:JSON.stringify({manifest:$("manifest").value})});
  if(r.ok){hint.style.color="var(--ok)";hint.textContent=`校验通过：已检查 ${r.checked} 项，样本数 ${r.detail?.expected_mutant_ids??"-"}。可以运行验收。`}
  else{hint.style.color="var(--bad)";hint.textContent="校验结果：发现待修正项 — "+(r.failures||[]).slice(0,3).join("；")}
 }catch(e){hint.style.color="var(--bad)";hint.textContent=e.message}finally{btn.disabled=false}}
async function runtimePreflight(){const btn=$("runtimePreflightBtn"),hint=$("runtimePreflightHint");btn.disabled=true;hint.style.color="var(--muted)";hint.textContent="正在基准程序上真实运行 T0/T1…";
 try{const r=await api("/api/runtime-preflight",{method:"POST",body:JSON.stringify({manifest:$("manifest").value})});
  if(r.ok){const c=r.checks||{};hint.style.color="var(--ok)";hint.textContent=`基线试跑通过：T0 ${c.t0?.tests??"-"} tests，T1 ${c.t1?.tests??"-"} tests，两套件已在基准程序上全部通过。`}
  else{hint.style.color="var(--bad)";hint.textContent="基线试跑结果：发现待修正项 — "+(r.failures||[]).slice(0,2).join("；")}
 }catch(e){hint.style.color="var(--bad)";hint.textContent=e.message}finally{btn.disabled=false}}
async function diagnose(){const btn=$("diagnoseBtn");btn.disabled=true;$("runHint").textContent="Core 正在真实执行，约 1 分钟…";
 try{const s=await api("/api/diagnose",{method:"POST",body:JSON.stringify({manifest:$("manifest").value,provider:$("provider").value,request:$("request").value})});
 const ok=!["FAILED","NEEDS_HUMAN"].includes(s.status);toast((ok?"诊断完成，状态：":"诊断结束，状态：")+s.status+(s.error?"；"+s.error:""),ok);currentId=s.task_id;await loadRuns(s.task_id)}catch(e){toast(e.message,false)}finally{btn.disabled=false;$("runHint").textContent=""}}
async function repairRun(id){const btn=$("repairBtn");btn.disabled=true;btn.textContent="复跑中，请稍候…";
 try{const r=await api(`/api/runs/${encodeURIComponent(id)}/repair`,{method:"POST",body:JSON.stringify({authorized_by:$("authBy").value,authorization_note:$("authNote").value,authorize:true})});
 const ok=!["FAILED","NEEDS_HUMAN","REPAIR_BUDGET_EXHAUSTED"].includes(r.status);toast((ok?"修复复验完成，状态：":"修复复验结束，状态：")+r.status+(r.error?"；"+r.error:""),ok);await loadRuns(id)}catch(e){toast(e.message,false);btn.disabled=false;btn.textContent="授权并复跑"}}
$("diagnoseBtn").onclick=diagnose;$("preflightBtn").onclick=preflight;$("runtimePreflightBtn").onclick=runtimePreflight;loadRuns().catch(e=>toast(e.message,false));
</script>
</body></html>
"""


class HttpError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_optional_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _read_log_tail(path: Path, limit: int = 12_000) -> str:
    text = _read_text(path)
    return text[-limit:] if len(text) > limit else text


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
                "logs": {
                    "stdout": _read_log_tail(directory / "verify.stdout.log"),
                    "stderr": _read_log_tail(directory / "verify.stderr.log"),
                    "timeout": _read_log_tail(directory / "verify.timeout.log"),
                },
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
    core_result = _read_optional_json(task_dir / "core" / "verify_result.json")
    if core_result is None:
        core_result = _read_optional_json(task_dir / "core" / "run_manifest.json")

    return {
        "task": _read_json(task_path),
        "core_result": core_result,
        "diagnosis": _read_json(task_dir / "diagnosis.json") if (task_dir / "diagnosis.json").is_file() else None,
        "repair_task_markdown": _read_text(task_dir / "repair_task.md"),
        "summary_markdown": _read_text(task_dir / "summary.md"),
        "rounds": _rounds(task_dir),
        "events": events,
        "core_logs": {
            "stdout": _read_log_tail(task_dir / "verify.stdout.log"),
            "stderr": _read_log_tail(task_dir / "verify.stderr.log"),
            "timeout": _read_log_tail(task_dir / "verify.timeout.log"),
        },
        "matrices": task_matrices(repo, task_dir),
    }


def list_runs(repo: Path) -> list[dict[str, Any]]:
    root = _runs_root(repo)
    if not root.is_dir():
        return []
    summaries = [item for path in root.iterdir() if path.is_dir() and (item := _run_summary(path))]
    return sorted(summaries, key=lambda x: x.get("task_id", ""), reverse=True)


def preflight(repo: Path, body: dict[str, Any]) -> dict[str, Any]:
    manifest = resolve_within(repo, str(body.get("manifest") or DEFAULT_MANIFEST))
    if not manifest.is_file():
        raise AgentToolError(f"manifest not found: {manifest}")
    report = verify_verification_manifest(manifest, repo)
    return {
        "ok": report.ok,
        "checked": report.checked,
        "failures": report.failures,
        "detail": report.detail,
        "manifest": str(manifest),
    }


def runtime_preflight_api(repo: Path, body: dict[str, Any]) -> dict[str, Any]:
    manifest = resolve_within(repo, str(body.get("manifest") or DEFAULT_MANIFEST))
    if not manifest.is_file():
        raise AgentToolError(f"manifest not found: {manifest}")
    timeout = int(body.get("timeout_s") or 60)
    return runtime_preflight(manifest, repo, timeout_s=timeout)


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
                elif evidence_match := re.fullmatch(
                    r"/api/runs/([A-Za-z0-9_-]+)/evidence/(M\d{3,})", path
                ):
                    task_dir = _task_dir(repo, evidence_match.group(1))
                    matrix_key = parse_qs(parsed.query).get("matrix", ["initial"])[0]
                    evidence = get_matrix_evidence(
                        task_dir, matrix_key, evidence_match.group(2)
                    )
                    self._send_json(200, evidence)
                elif match := re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)", path):
                    self._send_json(200, get_run_detail(repo, match.group(1)))
                else:
                    self._send_json(404, {"error": "not found"})
            except HttpError as exc:
                self._send_json(exc.status, {"error": str(exc)})
            except AgentToolError as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - local API boundary
                self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})

        def do_POST(self) -> None:  # noqa: N802
            try:
                self._check_loopback_host()
                path = urlparse(self.path).path
                body = self._body()
                if path == "/api/diagnose":
                    self._send_json(200, diagnose(repo, body))
                elif path == "/api/preflight":
                    self._send_json(200, preflight(repo, body))
                elif path == "/api/runtime-preflight":
                    self._send_json(200, runtime_preflight_api(repo, body))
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
