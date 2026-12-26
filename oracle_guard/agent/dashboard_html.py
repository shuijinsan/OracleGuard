"""Built-in single-page dashboard markup (vanilla HTML/CSS/JS).

The page is served by :mod:`oracle_guard.agent.web`. Backend JSON field names and
status codes stay stable; Chinese business labels come from the terminology API
with the embedded fallback below.
"""

DASHBOARD_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%233157ff'/%3E%3Cpath d='M9 16l5 5 9-11' fill='none' stroke='white' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E" />
<title>OracleGuard Agent · AI 编程质量验收台</title>
<style>
:root{
  --bg:#f4f6fb;--panel:#fff;--ink:#172033;--muted:#667085;--line:#e4e8f0;
  --brand:#3157ff;--brand-dark:#233fbd;--ok:#067647;--ok-bg:#ecfdf3;
  --warn:#b54708;--warn-bg:#fffaeb;--bad:#b42318;--bad-bg:#fef3f2;
  --info:#175cd3;--info-bg:#eff8ff;--shadow:0 10px 30px rgba(23,32,51,.08);
  --radius:16px;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);
 font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
button,input,select,textarea{font:inherit}
button{cursor:pointer}
button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,
[tabindex]:focus-visible{outline:3px solid rgba(49,87,255,.35);outline-offset:2px}
h1,h2,h3,h4{line-height:1.3;margin:0}
a{color:var(--brand)}
.topnav{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.94);backdrop-filter:blur(8px);
 border-bottom:1px solid var(--line);display:flex;align-items:center;gap:18px;padding:10px 22px;flex-wrap:wrap}
.brand{font-weight:850;font-size:16px;letter-spacing:.2px;white-space:nowrap}
.brand small{color:var(--muted);font-weight:600;margin-left:6px}
.navtabs{display:flex;gap:4px;flex-wrap:wrap}
.navtabs button{border:0;background:transparent;padding:8px 13px;border-radius:10px;color:var(--muted);font-weight:650}
.navtabs button[aria-selected="true"]{background:var(--info-bg);color:var(--info)}
.wrap{max-width:1240px;margin:0 auto;padding:22px}
.view{display:none}.view.active{display:block}
.hero{background:linear-gradient(120deg,#101a40,#263b8f 58%,#3157ff);color:#fff;border-radius:22px;padding:38px 40px;box-shadow:var(--shadow)}
.hero h1{font-size:30px;max-width:880px}.hero p{color:#d7defc;font-size:16px;max-width:880px;margin:14px 0 22px}
.hero-actions{display:flex;gap:12px;flex-wrap:wrap}
.btn{border:1px solid var(--line);background:#fff;color:var(--ink);border-radius:11px;padding:10px 16px;font-weight:750;display:inline-flex;align-items:center;gap:7px;text-decoration:none}
.btn.primary{background:var(--brand);border-color:var(--brand);color:#fff}
.btn.primary:hover{background:var(--brand-dark)}
.btn.light{background:rgba(255,255,255,.14);border-color:rgba(255,255,255,.35);color:#fff}
.btn:disabled{opacity:.55;cursor:not-allowed}
.btn.sm{padding:7px 11px;font-size:12.5px;border-radius:9px}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:16px}
.grid2{display:grid;grid-template-columns:1.15fr .85fr;gap:16px}
.work-grid{display:grid;grid-template-columns:340px minmax(0,1fr);gap:16px;align-items:start}
.work-grid>.card{min-width:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);padding:20px;box-shadow:var(--shadow)}
.card h2{font-size:17px;margin-bottom:12px}.card h3{font-size:15px;margin-bottom:9px}
.muted{color:var(--muted)}.hint{color:var(--muted);font-size:12.5px}
.kv{display:grid;grid-template-columns:132px 1fr;gap:7px 12px;margin:9px 0}.kv .k{color:var(--muted)}
.pill{display:inline-flex;align-items:center;gap:5px;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:750;white-space:nowrap}
.pill.gray{background:#f2f4f7;color:#475467}.pill.blue{background:var(--info-bg);color:var(--info)}
.pill.green{background:var(--ok-bg);color:var(--ok)}.pill.red{background:var(--bad-bg);color:var(--bad)}
.pill.orange{background:var(--warn-bg);color:var(--warn)}
label.fld{display:block;font-weight:700;margin:13px 0 5px}
input[type=text],input[type=checkbox],select,textarea{font:inherit}
input.txt,select,textarea{width:100%;border:1px solid #cfd6e4;border-radius:10px;padding:9px 11px;background:#fff;color:var(--ink)}
textarea{min-height:66px;resize:vertical}
.steps{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;counter-reset:step}
.step{border:1px solid var(--line);border-radius:14px;padding:15px;background:#fff;position:relative}
.step .num{width:28px;height:28px;border-radius:50%;background:var(--info-bg);color:var(--info);font-weight:850;display:grid;place-items:center;margin-bottom:9px}
.step.done .num{background:var(--ok-bg);color:var(--ok)}
.step.active .num{background:var(--brand);color:#fff}
.flow{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px}
.flow .arrow{color:var(--muted)}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:11px;margin:14px 0}
.metric{border:1px solid var(--line);border-radius:14px;padding:13px 15px;background:#fff}
.metric .k{color:var(--muted);font-size:12.5px}.metric .v{font-size:24px;font-weight:850;margin-top:2px}
.layer{margin-top:16px}.layer>.layer-h{display:flex;align-items:center;gap:10px;margin-bottom:10px}
.layer .idx{width:24px;height:24px;border-radius:8px;background:var(--ink);color:#fff;font-size:12px;font-weight:850;display:grid;place-items:center}
.verdict{border-radius:16px;padding:18px 20px;border:1px solid}
.verdict.red{background:var(--bad-bg);border-color:#fda29b}
.verdict.green{background:var(--ok-bg);border-color:#73dcb1}
.verdict.amber{background:var(--warn-bg);border-color:#fedf89}
.verdict.gray{background:#f2f4f7;border-color:#d0d5dd}
.verdict h3{font-size:18px;margin-bottom:7px}
.matrix-tabs,.filters{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}
.tab-btn,.filter-btn{border:1px solid var(--line);background:#fff;border-radius:999px;padding:7px 12px;font-size:12.5px;color:var(--muted);font-weight:700}
.tab-btn[aria-selected="true"],.filter-btn[aria-pressed="true"]{border-color:var(--brand);background:var(--info-bg);color:var(--info)}
.matrix-search{max-width:270px;padding:8px 11px;border:1px solid #cfd6e4;border-radius:10px}
.mutant-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:11px;margin-top:10px}
.mutant-card{text-align:left;border:1px solid var(--line);border-radius:14px;padding:13px;background:#fff;color:var(--ink)}
.mutant-card:hover{border-color:var(--brand);box-shadow:0 0 0 3px rgba(49,87,255,.1)}
.mutant-card.LOST{border-color:#fda29b;background:var(--bad-bg)}
.mutant-card.GAINED{border-color:#73dcb1;background:var(--ok-bg)}
.mutant-card.RETAINED{border-color:#b2ccff;background:var(--info-bg)}
.mutant-card.SURVIVED_BOTH{border-color:#fedf89;background:var(--warn-bg)}
.mutant-card.INVALID{border-color:#d0d5dd;background:#f2f4f7}
.mutant-card .top{display:flex;justify-content:space-between;gap:8px;align-items:flex-start;margin-bottom:6px}
.mutant-card .name{font-weight:750;font-size:13.5px}
.mutant-card .fn{color:var(--muted);font-size:12px;margin:3px 0 7px}
.mutant-card .states{font-size:12px;color:var(--muted);font-family:ui-monospace,Consolas,monospace}
.evidence-pop{margin-top:12px;border:1px solid var(--line);border-radius:14px;padding:15px;background:#fcfdff}
pre.code{background:#0d1426;color:#dbe6ff;padding:13px;border-radius:12px;overflow:auto;max-height:340px;
 font:12px/1.6 ui-monospace,SFMono-Regular,Consolas,monospace;white-space:pre-wrap;word-break:break-word;margin:8px 0}
details.disclosure{border:1px solid var(--line);border-radius:13px;padding:12px 14px;background:#fff;margin-top:10px}
details.disclosure>summary{cursor:pointer;font-weight:750}
.timeline{list-style:none;margin:10px 0 0;padding:0;border-left:2px solid var(--line)}
.timeline li{position:relative;padding:0 0 14px 18px}
.timeline li::before{content:"";position:absolute;left:-7px;top:4px;width:12px;height:12px;border-radius:50%;background:var(--brand);border:2px solid #fff;box-shadow:0 0 0 2px var(--line)}
.timeline li.warn::before{background:var(--warn)}.timeline li.bad::before{background:var(--bad)}.timeline li.ok::before{background:var(--ok)}
.timeline .ts{color:var(--muted);font-size:11.5px;font-family:ui-monospace,Consolas,monospace}
.run-item{width:100%;text-align:left;border:1px solid var(--line);background:#fff;border-radius:13px;padding:12px 13px;margin-bottom:9px}
.run-item.active{border-color:var(--brand);box-shadow:0 0 0 3px rgba(49,87,255,.12)}
.run-item .id{font-family:ui-monospace,Consolas,monospace;font-size:12px;font-weight:750}
.run-item .meta{display:flex;justify-content:space-between;gap:8px;color:var(--muted);font-size:12px;margin-top:5px;flex-wrap:wrap}
.compare{width:100%;border-collapse:collapse;margin-top:8px}
.compare th,.compare td{border-bottom:1px solid var(--line);padding:9px 10px;text-align:left}
.compare th{background:#f8fafc;color:#475467;font-size:12px}
.toast{position:fixed;right:22px;bottom:22px;max-width:520px;border-radius:12px;padding:12px 15px;box-shadow:var(--shadow);display:none;z-index:50}
.toast.err{display:block;background:var(--bad-bg);color:var(--bad);border:1px solid #fda29b}
.toast.ok{display:block;background:var(--ok-bg);color:var(--ok);border:1px solid #73dcb1}
.progress{display:flex;flex-direction:column;gap:9px;margin-top:12px}
.pstep{display:flex;gap:10px;align-items:center;color:var(--muted);font-weight:650}
.pstep .dot{width:22px;height:22px;border-radius:50%;background:#eef1f7;display:grid;place-items:center;font-size:12px}
.pstep.active{color:var(--info)}.pstep.active .dot{background:var(--info-bg);color:var(--info)}
.pstep.done{color:var(--ok)}.pstep.done .dot{background:var(--ok-bg);color:var(--ok)}
.pstep.fail{color:var(--bad)}.pstep.fail .dot{background:var(--bad-bg);color:var(--bad)}
.checkrow{display:flex;gap:9px;align-items:flex-start;margin:10px 0}
.ai-explain{margin-top:12px;border:1px solid var(--line);border-left:4px solid var(--brand);background:#f8faff;border-radius:12px;padding:13px 15px}
.ai-explain ol{margin:7px 0 0;padding-left:20px}.ai-explain li{margin:4px 0}
.checkrow input{margin-top:4px;width:17px;height:17px}
.doclist{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:11px}
.doclist .doc{border:1px solid var(--line);border-radius:13px;padding:13px;background:#fff}
.doc code{font-size:12px;color:var(--info)}
@media(max-width:1100px){.work-grid{grid-template-columns:1fr}}
@media(max-width:980px){.grid3,.grid2,.steps{grid-template-columns:1fr}.hero{padding:28px 22px}.hero h1{font-size:23px}.wrap{padding:15px}}
@media(max-width:560px){.kv{grid-template-columns:1fr}.topnav{padding:9px 13px}.navtabs button{padding:7px 9px;font-size:13px}.metrics{grid-template-columns:repeat(2,1fr)}}
</style>
</head>
<body>
<nav class="topnav" aria-label="主导航">
  <div class="brand">OracleGuard<small>AI 编程质量验收台</small></div>
  <div class="navtabs" role="tablist" aria-label="页面分区">
    <button role="tab" id="tab-home" aria-controls="view-home" aria-selected="true" onclick="showView('home')">产品首页</button>
    <button role="tab" id="tab-quick" aria-controls="view-quick" aria-selected="false" onclick="showView('quick')">快速体验</button>
    <button role="tab" id="tab-verify" aria-controls="view-verify" aria-selected="false" onclick="showView('verify')">质量验收</button>
    <button role="tab" id="tab-runs" aria-controls="view-runs" aria-selected="false" onclick="showView('runs')">任务记录</button>
    <button role="tab" id="tab-jobs" aria-controls="view-jobs" aria-selected="false" onclick="showView('jobs')">后台任务</button>
    <button role="tab" id="tab-eval" aria-controls="view-eval" aria-selected="false" onclick="showView('eval')">Agent 评测</button>
    <button role="tab" id="tab-about" aria-controls="view-about" aria-selected="false" onclick="showView('about')">原理与评估</button>
  </div>
</nav>
<main class="wrap">

<section id="view-home" class="view active" role="tabpanel" aria-labelledby="tab-home">
  <div class="hero">
    <h1>AI 写完代码，如何确认原有质量保障能力依然可靠？</h1>
    <p>OracleGuard 帮助开发团队检查 AI 修改代码和测试之后，原有测试发现错误的能力是否得到保留，识别隐藏的质量风险，并提供可复核的验收依据。</p>
    <div class="hero-actions">
      <button class="btn light" onclick="showView('quick');startTutorial()">▶ 一分钟体验真实案例</button>
      <button class="btn primary" onclick="showView('verify')">创建质量验收任务</button>
    </div>
  </div>
  <div class="grid3">
    <div class="card"><h3>给非技术管理者</h3><p class="muted">看到的是“质量能力是否保留”的业务结论：总分上升的同时，关键边界检测可能正在丢失，风险项和修复证据一并呈现。</p></div>
    <div class="card"><h3>给产品与测试负责人</h3><p class="muted">逐项对比修改前后的错误检出集合，保留、新增、丢失一目了然；修复需人工授权，并在同一冻结范围内复验。</p></div>
    <div class="card"><h3>给开发与 AI 编程使用者</h3><p class="muted">复用现有 pytest 与冻结变异样本，输出断言、日志、Manifest 哈希和 JSON 证据，可接入 CI 与代码评审。</p></div>
  </div>
  <div class="grid2" style="margin-top:16px">
    <div class="card">
      <h2>四步工作流程</h2>
      <div class="flow">
        <span class="pill blue">1 校验验收配置</span><span class="arrow">→</span>
        <span class="pill blue">2 基线试跑</span><span class="arrow">→</span>
        <span class="pill blue">3 逐项验收对比</span><span class="arrow">→</span>
        <span class="pill green">4 授权修复与复验</span>
      </div>
      <p class="hint" style="margin-top:12px">配置完整性与测试可运行性由系统按原有验证契约自动执行；专业参数保留在“高级检查”中。</p>
      <h3 style="margin-top:16px">代表性实验成果（历史归档）</h3>
      <table class="compare">
        <thead><tr><th>案例</th><th>表面分数</th><th>逐项结论</th></tr></thead>
        <tbody>
          <tr><td>S01 列表格式化受控样例</td><td>63.6% → 90.9%</td><td><span class="pill red">丢失 M012 检出</span> 新增 M006–M009 单列记录</td></tr>
          <tr><td>ShippingCalc 历史项目</td><td>17/17 → 14/17</td><td><span class="pill red">M14/M15/M17 丢失</span> 归档数据，本轮未重跑</td></tr>
        </tbody>
      </table>
    </div>
    <div class="card">
      <h2>技术原理与文档</h2>
      <p class="muted">核心机制：同一基准程序 P、修改前测试 T0、修改后测试 T1、冻结的人为构造错误版本 M 与验收配置 Manifest；Core 按检出集合计算 Lost/Gained/Retained，证据不足时给出 INCONCLUSIVE。</p>
      <details class="disclosure">
        <summary>查看技术名词对照</summary>
        <div id="homeTerms" class="hint" style="margin-top:8px"></div>
      </details>
      <p class="hint" style="margin-top:12px">完整说明见仓库文档：PRODUCT.md、PRD.md、SOLUTION_COMPARISON.md、AGENT_DESIGN.md、AI_EVALUATION.md、ACCEPTANCE_CRITERIA.md。</p>
      <button class="btn sm" onclick="showView('about')">进入原理与评估</button>
    </div>
  </div>
</section>

<section id="view-quick" class="view" role="tabpanel" aria-labelledby="tab-quick">
  <div class="card">
    <h2>一分钟交互教学：分数提高，为什么仍有质量风险？</h2>
    <p class="muted">以下使用内置 S01 受控实验的历史归档数据；错误版本是人为构造的变异样本，用于检验测试能力，并非业务代码中的真实线上缺陷。</p>
    <div class="steps" style="margin-top:14px">
      <div class="step" id="tstep1"><div class="num">1</div><b>修改前</b><p class="hint">原有测试能发现 11 种人为构造错误中的 <b>7</b> 种。</p></div>
      <div class="step" id="tstep2"><div class="num">2</div><b>AI 修改后</b><p class="hint">新测试能发现其中 <b>10</b> 种，检出率 63.6% → 90.9%。</p></div>
      <div class="step" id="tstep3"><div class="num">3</div><b>逐项对比</b><p class="hint">保留 6 项、新增 4 项、<b style="color:var(--bad)">丢失 1 项（M012）</b>；丢失项独立列出并优先修复，新增项单独记录。</p></div>
      <div class="step" id="tstep4"><div class="num">4</div><b>修复与复验</b><p class="hint">恢复两个二元列表断言后，M012 重新被发现，同范围复验无丢失。</p></div>
    </div>
    <div class="grid2" style="margin-top:14px">
      <div class="card" style="box-shadow:none;background:#fbfcff">
        <h3>M012 具体发生了什么</h3>
        <div class="kv">
          <div class="k">触发输入</div><div><code>["a", "b"]</code></div>
          <div class="k">正确行为</div><div><code>a and b</code></div>
          <div class="k">人为构造的错误行为</div><div><code>b and b</code></div>
          <div class="k">修改前测试 T0</div><div><span class="pill green">成功发现错误</span> 8 个测试，2 个失败断言</div>
          <div class="k">修改后测试 T1</div><div><span class="pill red">错误通过测试</span> 10 个测试全部通过</div>
        </div>
        <p class="hint">原因：新增边界用例提高了总体检出数，但二元列表连接词的参数化断言被弱化，导致关键样本 M012 从“能抓到”变成“漏检”。</p>
      </div>
      <div class="card" style="box-shadow:none;background:#fbfcff">
        <h3>用真实执行验证</h3>
        <p class="hint">一键按顺序完成：验收配置完整性检查 → 基准程序试跑 → S01 真实验收。验收约需 40–60 秒。</p>
        <button class="btn primary" id="guidedBtn" onclick="runGuided()">▶ 一键体验真实验收</button>
        <div class="progress" id="guidedProgress" aria-live="polite"></div>
        <div id="guidedResult" style="margin-top:12px"></div>
      </div>
    </div>
  </div>
</section>

<section id="view-verify" class="view" role="tabpanel" aria-labelledby="tab-verify">
  <div class="work-grid">
    <div class="card" style="align-self:start">
      <h2>创建质量验收任务</h2>
      <label class="fld" for="manifestInput">验收配置文件（Manifest）</label>
      <input class="txt" id="manifestInput" type="text" list="manifestOptions" value="results/verification_manifests/S01_natural_list.json" placeholder="选择或填写仓库内相对路径" />
      <datalist id="manifestOptions"></datalist>
      <p class="hint" id="manifestHint">内置 S01 配置绑定基准程序、修改前后测试与冻结错误样本；也可填写其他已版本化配置的仓库相对路径。</p>
      <label class="fld" for="manifestFile">上传本地 Manifest（可选）</label>
      <input class="txt" id="manifestFile" type="file" accept=".json,application/json" />
      <div style="margin:8px 0 4px"><button class="btn sm" id="uploadManifestBtn" type="button" onclick="uploadManifest()">上传并选择该配置</button></div>
      <p class="hint">上传只保存到本仓库 <code>agent_uploads/manifests/</code>；Manifest 内引用的测试、基准程序和变异样本仍须位于当前仓库并通过完整性检查。</p>
      <label class="fld" for="providerSel">结果分析方式</label>
      <select id="providerSel">
        <option value="deterministic">本地规则分析（零 Token）</option>
        <option value="deepseek">AI 智能分析（使用本机 .env 配置）</option>
      </select>
      <label class="fld" for="requestInput">本次代码修改目标（可选）</label>
      <textarea id="requestInput" placeholder="例如：优化列表展示后，确认原有测试的错误检出能力保持完整。"></textarea>
      <div style="margin-top:14px;display:flex;gap:10px;flex-wrap:wrap">
        <button class="btn primary" id="diagnoseBtn" onclick="diagnose()">开始验收</button>
        <button class="btn" id="advPreflightBtn" onclick="preflightOnly()">检查配置完整性</button>
        <button class="btn" id="advRuntimeBtn" onclick="runtimeOnly()">基线试跑</button>
      </div>
      <div id="formHint" class="hint" style="margin-top:10px" aria-live="polite"></div>
      <details class="disclosure">
        <summary>高级设置与配置来源</summary>
        <p class="hint" style="margin-top:8px">验收配置由 <code>oracle_guard freeze</code> 与版本化 Manifest 生成，记录文件字节哈希、目标函数哈希、T0/T1 与冻结变异绑定。当前支持版本化配置下拉、仓库相对路径和本地 JSON 上传；跨仓库浏览与任意授权仓库切换仍需在启动服务时指定目标仓库。</p>
      </details>
    </div>
    <div id="verifyResult" class="card" style="min-height:300px">
      <h2>验收结果</h2>
      <div class="empty-hint hint">使用默认 S01 配置点击“开始验收”，或从“任务记录”打开历史任务。</div>
    </div>
  </div>
</section>

<section id="view-runs" class="view" role="tabpanel" aria-labelledby="tab-runs">
  <div class="work-grid">
    <div class="card" style="align-self:start">
      <h2>任务记录</h2>
      <div id="runList"><p class="hint">任务会显示在这里。</p></div>
    </div>
    <div id="runsDetail" class="card" style="min-height:300px">
      <h2>任务详情</h2>
      <p class="hint">选择左侧任务查看六层验收结果、修复轮次与报告。</p>
    </div>
  </div>
</section>

<section id="view-jobs" class="view" role="tabpanel" aria-labelledby="tab-jobs">
  <div class="card">
    <h2>后台任务：长验收不占用当前页面</h2>
    <p class="muted">验收和修复复验需要启动真实 Python 子进程，通常要几十秒。后台任务把这类长任务放到本机线程池执行，页面只读取状态与事件；同一幂等键的重复提交会复用原任务，不会重复执行一次验收。</p>
    <p class="hint">证据边界：这是单机线程池，不是分布式队列；运行中取消只记录请求，不会强杀已经启动的验收子进程；进程重启后残留任务标记为 INTERRUPTED，需要重跑或从任务 checkpoint 继续。</p>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px">
      <div>
        <label class="fld" for="jobManifest">验收配置文件（Manifest）</label>
        <input class="txt" id="jobManifest" type="text" value="results/verification_manifests/S01_natural_list.json" />
      </div>
      <div>
        <label class="fld" for="jobRequest">本次目标（可选）</label>
        <input class="txt" id="jobRequest" type="text" placeholder="AI 修改测试后确认关键边界仍被检出" />
      </div>
      <div>
        <label class="fld" for="jobIdem">幂等键（可选）</label>
        <input class="txt" id="jobIdem" type="text" placeholder="同一键重复提交会复用已有任务" />
      </div>
    </div>
    <div class="hero-actions" style="margin-top:12px">
      <button class="btn primary" onclick="submitJob()">后台运行验收</button>
      <button class="btn" onclick="loadJobs()">刷新任务列表</button>
    </div>
  </div>
  <div class="work-grid" style="margin-top:16px">
    <div class="card" style="align-self:start">
      <h2>最近后台任务</h2>
      <div id="jobList"><p class="hint">后台任务会显示在这里。</p></div>
    </div>
    <div class="card" style="min-height:300px">
      <h2>任务状态</h2>
      <div id="jobDetail" class="hint">选择左侧任务查看状态、关联验收任务和实时事件。</div>
      <h3 style="margin-top:16px">实时事件（SSE）</h3>
      <ul id="jobEvents" class="hint"><li>等待事件…</li></ul>
    </div>
  </div>
</section>

<section id="view-eval" class="view" role="tabpanel" aria-labelledby="tab-eval">
  <div class="card">
    <h2>Agent 评测：路由、轨迹策略与工具安全</h2>
    <p class="muted">这里运行仓库自带的确定性离线评测集：路由用例检查 Supervisor 在给定状态下会选哪个节点，轨迹用例检查策略约束（例如未授权不得进入补丁应用），工具安全检查注册表里的写工具是否都要求审批。全程离线、无网络、不调用任何模型。</p>
    <p class="hint">证据边界：这是规则与契约层面的回归门禁，不是大模型 benchmark，也不能据此推断线上成功率。</p>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px">
      <div>
        <label class="fld" for="evalSuite">用例文件</label>
        <select class="txt" id="evalSuite"></select>
      </div>
    </div>
    <div class="hero-actions" style="margin-top:12px">
      <button class="btn primary" id="runEvalBtn" onclick="runEval()">运行离线评测</button>
      <button class="btn" onclick="loadEvalSuites()">刷新用例文件</button>
    </div>
    <p class="muted" id="evalVerdict" style="margin-top:12px">尚未运行。点击“运行离线评测”得到当前基线。</p>
  </div>
  <div class="card" style="margin-top:16px">
    <h2>评测指标</h2>
    <div class="metrics" id="evalMetrics">
      <div class="metric"><div class="k">路由用例</div><div class="v">—</div></div>
      <div class="metric"><div class="k">轨迹策略</div><div class="v">—</div></div>
      <div class="metric"><div class="k">工具安全</div><div class="v">—</div></div>
      <div class="metric"><div class="k">用例总数</div><div class="v">—</div></div>
    </div>
    <h3 style="margin-top:16px">用例明细</h3>
    <div id="evalCases"><p class="hint">运行后列出每条用例的期望与实际。</p></div>
  </div>
</section>

<section id="view-about" class="view" role="tabpanel" aria-labelledby="tab-about">
  <div class="card">
    <h2>原理、评估与项目文档</h2>
    <p class="muted">OracleGuard 是“逐项检出能力保留门禁”：新增检出单独记录，原有丢失独立成项并优先处理；证据待补齐时先展示待核对范围，再给出最终验收结论。覆盖率衡量代码是否被执行，变异检出衡量断言是否有效，二者互补。</p>
    <div class="metrics">
      <div class="metric"><div class="k">S01 有效样本</div><div class="v">11</div></div>
      <div class="metric"><div class="k">修改前检出</div><div class="v">7</div></div>
      <div class="metric"><div class="k">修改后检出</div><div class="v">10</div></div>
      <div class="metric"><div class="k">确认丢失</div><div class="v" style="color:var(--bad)">1</div></div>
    </div>
    <h3>文档入口（仓库文件）</h3>
    <div class="doclist">
      <div class="doc"><b>产品说明</b><br><code>PRODUCT.md</code></div>
      <div class="doc"><b>产品需求</b><br><code>PRD.md</code></div>
      <div class="doc"><b>交互设计</b><br><code>PRODUCT_DESIGN.md</code></div>
      <div class="doc"><b>方案对比</b><br><code>SOLUTION_COMPARISON.md</code></div>
      <div class="doc"><b>Agent 架构</b><br><code>AGENT_DESIGN.md</code></div>
      <div class="doc"><b>AI Eval 口径</b><br><code>AI_EVALUATION.md</code></div>
      <div class="doc"><b>验收清单</b><br><code>ACCEPTANCE_CRITERIA.md</code></div>
      <div class="doc"><b>UX 审计</b><br><code>UX_AUDIT.md</code></div>
      <div class="doc"><b>最终报告</b><br><code>FINAL_ACCEPTANCE_REPORT.md</code></div>
      <div class="doc"><b>简历证据</b><br><code>RESUME_EVIDENCE.md</code></div>
    </div>
    <details class="disclosure">
      <summary>技术状态码与术语对照</summary>
      <div id="aboutTerms" class="hint" style="margin-top:8px"></div>
    </details>
  </div>
</section>

</main>
<div id="toast" class="toast" role="status" aria-live="polite"></div>

<script>
const $=id=>document.getElementById(id);
const FALLBACK={field:{manifest:"验收配置文件",provider:"结果分析方式",deterministic:"本地规则分析",deepseek:"AI 智能分析",request:"本次代码修改目标",t0:"修改前的测试",t1:"修改后的测试",baseline:"基准程序",mutant:"人为构造的错误版本",diff:"具体修改内容",stdout:"标准输出日志",stderr:"错误输出日志"},
 category:{LOST:"原有检出能力丢失",GAINED:"新增错误检出能力",RETAINED:"原有检出能力保留",SURVIVED_BOTH:"新旧测试均漏检",INVALID:"样本证据异常"},
 decision:{REGRESSION:"发现质量退化",NO_OBSERVED_REGRESSION:"当前验证范围内未观察到退化",INCONCLUSIVE:"验收证据不足"},
 task_status:{CREATED:"任务已创建",COLLECTING_GIT:"读取代码上下文",VERIFYING:"验收执行中",ANALYZING_EVIDENCE:"分析验收证据",AWAITING_REPAIR_AUTHORIZATION:"等待确认修复方案",REPAIR_RUNNING:"修复复验执行中",REPAIR_VERIFIED:"修复复验完成",REPAIR_BUDGET_EXHAUSTED:"修复轮次已用完",COMPLETED:"验收完成",NEEDS_HUMAN:"需要人工核对证据",FAILED:"任务执行中断"},
 event:{task_created:"任务已创建",git_context:"代码上下文已读取",verify_completed:"验收执行完成",verify_failed:"验收结果读取异常",verify_timeout:"验收执行超时",verify_inconclusive:"验收证据不足",state_changed:"任务状态更新",repair_started:"授权修复已开始",repair_completed:"修复复验完成",repair_failed:"修复轮执行中断"}};
let TERMS=FALLBACK;
const FRIENDLY={M012:{feature:"列表自然语言格式化",name:"两个元素的连接词误用最后一项",symptom:"两个元素的连接结果被固定成最后一个元素；输入 [\"a\",\"b\"] 时，错误版本输出 “b and b”，正确输出应为 “a and b”。",impact:"二元列表的自然语言拼接失去测试保护，后续重构可能再次产生错误输出而测试全部通过。",advice:"恢复两个元素与多元素连接词的参数化断言，并保留新增边界用例。",source:"人为构造变异样本（mutants/manifest.json），用于检验测试有效性，并非业务代码中的真实线上缺陷。"}};
const FEATURE_NAMES={natural_list:"列表自然语言格式化",ShippingCalc:"运费计算"};
let runs=[],currentId=null,detailData=null,busy=false;
let matrixState={key:"initial",filter:"ALL",q:""},evidenceToken=0,detailToken=0;
let repairCandidates=[],runListTimer=null;
const DEFAULT_REPAIR_FILE="fixtures/repairs/S01_M012_repaired_candidate.py";
const DEFAULT_MANIFEST="results/verification_manifests/S01_natural_list.json";

function T(group,key){return (TERMS[group]&&TERMS[group][key])||(FALLBACK[group]&&FALLBACK[group][key])||key}
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function val(v){if(v==null||v==="")return "—";if(typeof v==="string")return v;return JSON.stringify(v)}
function pct(x){return typeof x==="number"?(x*100).toFixed(1)+"%":"—"}
function toast(msg,ok=true){const t=$("toast");t.className="toast "+(ok?"ok":"err");t.textContent=msg;clearTimeout(t._h);t._h=setTimeout(()=>t.className="toast",5200)}
function showView(name,opts={}){
 if(!VIEWS.includes(name))name="home";
 document.querySelectorAll(".view").forEach(v=>v.classList.remove("active"));
 $("view-"+name).classList.add("active");
 document.querySelectorAll(".navtabs [role=tab]").forEach(b=>{const on=b.id==="tab-"+name;b.setAttribute("aria-selected",on?"true":"false");b.tabIndex=on?0:-1});
 if(!opts.fromHash&&routeFromHash()!==name&&history.replaceState)history.replaceState(null,"","#"+name);
 if(name==="verify"||name==="runs"){
  if(detailData)renderActiveDetail();else if(name==="runs")renderRunList();
 }
 if(name==="jobs")loadJobs();
 if(name==="eval")loadEvalSuites();
}
async function api(path,options){
 const r=await fetch(path,{headers:{"Content-Type":"application/json"},...options});
 const data=await r.json().catch(()=>({}));
 if(!r.ok)throw new Error(data.error||("HTTP "+r.status));
 return data;
}
async function withBusy(btn,pending,fn){
 if(busy){toast("当前有验收任务正在执行，请等待完成。",false);return}
 busy=true;const old=btn?btn.textContent:"";if(btn){btn.disabled=true;if(pending)btn.textContent=pending}
 try{return await fn()}finally{busy=false;if(btn){btn.disabled=false;btn.textContent=old}}
}
function stopRunListPolling(){if(runListTimer){clearInterval(runListTimer);runListTimer=null}}
function startRunListPolling(){
 stopRunListPolling();
 runListTimer=setInterval(async()=>{
  try{runs=await api("/api/runs");renderRunList()}catch(e){/* 轮询失败不打断主请求 */}
 },1200);
}
async function submitDiagnosis(payload){
 startRunListPolling();
 try{
  return await api("/api/diagnose",{method:"POST",body:JSON.stringify(payload)});
 }finally{
  stopRunListPolling();
 }
}
function repairCandidateOptions(){
 const items=repairCandidates.length?repairCandidates:[{path:DEFAULT_REPAIR_FILE,name:"S01_M012_repaired_candidate.py"}];
 return items.map(x=>`<option value="${esc(x.path)}" ${x.path===DEFAULT_REPAIR_FILE?"selected":""}>${esc(x.name)}</option>`).join("");
}
function toneDecision(d){if(d==="REGRESSION")return "red";if(d==="NO_OBSERVED_REGRESSION")return "green";if(d==="INCONCLUSIVE")return "amber";return "gray"}
function toneTask(s){if(["REPAIR_VERIFIED","COMPLETED"].includes(s))return "green";if(["REGRESSION","AWAITING_REPAIR_AUTHORIZATION","FAILED","REPAIR_BUDGET_EXHAUSTED"].includes(s))return "red";if(["REPAIR_RUNNING","VERIFYING","ANALYZING_EVIDENCE"].includes(s))return "blue";if(["NEEDS_HUMAN"].includes(s))return "amber";return "gray"}
function toneRepair(s){return s==="REPAIR_VERIFIED"?"green":["FAILED","REPAIR_BUDGET_EXHAUSTED"].includes(s)?"red":"amber"}

async function loadTerms(){try{const p=await api("/api/terminology");TERMS={...FALLBACK,...p.terms};renderTermLists()}catch(e){renderTermLists()}}
function termListHtml(group,title){return `<p><b>${title}</b>：`+Object.entries(TERMS[group]||{}).map(([k,v])=>`<span class="pill gray" style="margin:2px">${esc(v)} <code>${esc(k)}</code></span>`).join(" ")+"</p>"}
function renderTermLists(){const html=["field","category","decision","task_status","event"].map(g=>termListHtml(g,{field:"界面字段",category:"样本变化",decision:"验收结论",task_status:"任务状态",event:"执行事件"}[g])).join("");["homeTerms","aboutTerms"].forEach(id=>{if($(id))$(id).innerHTML=html})}

async function loadRuns(selectId){
 runs=await api("/api/runs");renderRunList();
 if(selectId)await selectRun(selectId);
 else if(currentId&&runs.some(x=>x.task_id===currentId))await selectRun(currentId);
}
function renderRunList(){
 if(!$("runList"))return;
 if(!runs.length){$("runList").innerHTML='<p class="hint">还没有任务，去“质量验收”运行第一次验收。</p>';return}
 $("runList").innerHTML=runs.map(x=>`<button class="run-item ${x.task_id===currentId?"active":""}" onclick="selectRun('${esc(x.task_id)}')">
  <div class="id">${esc(x.task_id)}</div>
  <div class="meta"><span class="pill ${toneTask(x.status)}">${esc(T("task_status",x.status)||x.status||"")}</span>
  <span class="pill ${toneDecision(x.core_decision)}">${esc(T("decision",x.core_decision)||x.core_decision||"")}</span></div>
  <div class="meta"><span>丢失：${(x.lost||[]).join(", ")||"—"}</span><span>${esc((x.created_utc||"").replace("T"," ").slice(0,16))}</span></div>
 </button>`).join("");
}
function activeDetailMount(){const name=routeFromHash();return name==="runs"?$("runsDetail"):$("verifyResult")}
function inactiveDetailMount(){const name=routeFromHash();return name==="runs"?$("verifyResult"):$("runsDetail")}
function resetInactiveDetail(){
 const other=inactiveDetailMount();
 if(!other)return;
 const isRuns=other.id==="runsDetail";
 other.innerHTML=isRuns
  ?'<h2>任务详情</h2><p class="hint">选择左侧任务查看六层验收结果、修复轮次与报告。</p>'
  :'<h2>验收结果</h2><div class="empty-hint hint">使用默认 S01 配置点击“开始验收”，或从“任务记录”打开历史任务。</div>';
}
function renderActiveDetail(){
 const name=routeFromHash();
 if(!detailData||(name!=="runs"&&name!=="verify"))return;
 renderDetailInto(activeDetailMount(),name==="runs");
 resetInactiveDetail();
}
async function selectRun(id){
 const token=++detailToken;
 currentId=id;matrixState={key:"initial",filter:"ALL",q:""};evidenceToken++;
 renderRunList();
 const mount=activeDetailMount();
 if(mount)mount.innerHTML='<h2>任务详情</h2><p class="hint">正在读取证据…</p>';
 try{
  const data=await api("/api/runs/"+encodeURIComponent(id));
  if(token!==detailToken||currentId!==id)return;
  detailData=data;
  renderActiveDetail();
 }catch(e){if(token!==detailToken)return;
  if(mount)mount.innerHTML='<h2>任务详情</h2><div class="verdict red"><h3>任务详情读取中断</h3><p>'+esc(e.message)+"</p><button class='btn sm' onclick=\"selectRun('"+esc(id)+"')\">重新读取</button></div>"}
}

function conclusionHtml(d){
 const t=d.task||{},c=d.core_result||{},g=d.diagnosis||{};
 const lost=g.lost||c.lost||[];const excluded=c.excluded||g.excluded||{};
 const rounds=d.rounds||[];const rr=[...rounds].reverse().map(x=>x.result).find(Boolean)||null;
 const repaired=t.status==="REPAIR_VERIFIED"||rr?.status==="REPAIR_VERIFIED"||
  (rr&&rr.core_exit_code===0&&(rr.core_decision==="NO_OBSERVED_REGRESSION"||Array.isArray(rr.lost)&&rr.lost.length===0));
 const repairFailed=["FAILED","REPAIR_BUDGET_EXHAUSTED"].includes(t.status)&&rounds.length;
 const invalid=["t0_invalid","t1_invalid","missing_in_either"].reduce((n,k)=>n+(excluded[k]||[]).length,0);
 const inconclusive=t.status==="NEEDS_HUMAN"||c.decision==="INCONCLUSIVE"||g.decision==="INCONCLUSIVE"||c.reason==="baseline_preflight"||invalid>0;
 const failed=t.status==="FAILED"&&!repairFailed;
 let main;
 if(repairFailed){main={tone:"amber",title:"修复轮已结束，初始退化仍待处理",body:`初始验收确认丢失 ${lost.join("、")||"—"}；最近修复轮状态为 ${T("task_status",rr?.status||t.status)||rr?.status||t.status}，可查看轮次日志后重新授权或调整候选。`,next:"查看修复轮日志与 Diff，使用同一验收配置重新执行。"}}
 else if(failed){main={tone:"red",title:"验收执行中断，已有日志与证据已保存",body:t.error||"执行日志已保存，可在“专业证据”中查看。",next:"核对测试环境与配置后，使用相同验收配置重新运行。"}}
 else if(repaired){main={tone:"green",title:"初始退化已修复，并在同一范围复验通过",
   body:`初始验收丢失 ${lost.join("、")||"—"}；第 ${rr?.round||rounds.length||1} 轮复验丢失集合为 ${(rr?.lost||[]).length?rr.lost.join("、"):"空"}，Core 结论为“${T("decision",rr?.core_decision)||rr?.core_decision||"当前验证范围内未观察到退化"}”。`,
   next:"查看修复前后指标、Diff 与授权记录，或导出验收报告。"}}
 else if(lost.length){main={tone:"red",title:"发现质量退化："+lost.length+" 项原有检出能力丢失",
   body:`新测试总体分数可能上升，但 ${lost.join("、")} 等样本从“成功发现错误”变为“错误通过测试”。新增项单独记录，丢失项在下方优先处理。`,
   next:t.status==="AWAITING_REPAIR_AUTHORIZATION"?"查看下方修复方案，确认后授权复跑。":"查看问题样本与修复轮次证据。"}}
 else if(inconclusive){main={tone:"amber",title:"验收证据待补齐，当前结论暂缓",body:c.reason||"存在执行异常、超时、XML 损坏、结果缺失或样本集合差异，样本已列入待核对区。",next:"按专业证据修正基线测试或配置后，在同一冻结范围复跑。"}}
 else if(c.decision==="NO_OBSERVED_REGRESSION"||t.status==="COMPLETED"){main={tone:"green",title:"当前验证范围内未观察到检出能力丢失",body:"修改前后的丢失集合为空，验收证据与报告可直接复核。",next:"导出验收报告或查看专业证据归档。"}}
 else{main={tone:"gray",title:"验收正在执行或等待状态确认",body:T("task_status",t.status)||t.status||"",next:"等待执行完成，或在任务记录中刷新。"}}
 let html=`<div class="verdict ${main.tone}" role="status"><h3>${esc(main.title)}</h3><p>${esc(main.body)}</p><p class="hint"><b>下一步：</b>${esc(main.next)}</p></div>`;
 if(lost.length&&inconclusive&&!repaired){
  html+=`<div class="verdict amber" style="margin-top:10px"><h3>同时存在待补充证据</h3><p>已确认丢失：${esc(lost.join("、"))}；另有 ${invalid} 个样本或基线项需要核对。两部分证据分别保留，补齐后复跑。</p></div>`;
 }
 return html;
}
function explanationHtml(d){
 const x=d.diagnosis?.explanation;if(!x)return "";
 const u=x.usage||{};
 const isAI=x.provider==="deepseek";
 const source=isAI?"AI 智能分析解释":"本地规则分析解释";
 const model=isAI?`模型 ${esc(x.model||u.model||"")} · ${esc(x.model_status||"")} · ${u.total_tokens??0} tokens`:"确定性规则 · 0 Token";
 const steps=Array.isArray(x.repair_steps)?x.repair_steps.filter(Boolean):[];
 return `<div class="ai-explain"><h4>结果解释与修复建议</h4>
  <p>${esc(x.summary||"")}</p>
  ${x.likely_cause?`<p class="hint"><b>可能原因：</b>${esc(x.likely_cause)}</p>`:""}
  ${steps.length?`<ol>${steps.map(s=>`<li>${esc(s)}</li>`).join("")}</ol>`:""}
  <p class="hint" style="margin-bottom:0">${source}；${model}。Core 判定与样本证据为最终验收依据。</p>
 </div>`;
}
function metricsHtml(d){
 const g=d.diagnosis||{},c=d.core_result||{},m0=(d.matrices||[])[0]||{};
 const score=g.mutation_score||c.mutation_score||m0.mutation_score||{};
 const lost=(g.lost||c.lost||m0.lost||[]).length,gained=(g.gained||c.gained||m0.gained||[]).length,retained=(g.retained||c.retained||m0.retained||[]).length;
 const total=(m0.items||[]).length||c.expected_mutant_ids?.length||"—";
 const denom=retained+lost;const keep=denom?retained/denom:null;
 const rr=[...(d.rounds||[])].reverse().map(x=>x.result).find(Boolean);
 const cards=[["修改前检出率",pct(score.t0)],["修改后检出率",pct(score.t1)],["原有能力保留率",keep==null?"—":pct(keep)],
  ["保留项",retained],["新增项",gained],["初始丢失项",lost],["有效样本",total]];
 if(rr)cards.push(["最近复验丢失项",Array.isArray(rr.lost)?rr.lost.length:"—"]);
 return `<div class="metrics">${cards.map(([k,v])=>`<div class="metric"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("")}</div>`;
}
function timelineHtml(d){
 const events=(d.events||[]).slice(-12).reverse();
 if(!events.length)return "";
 const bad=new Set(["verify_failed","verify_timeout","repair_failed"]),warn=new Set(["verify_inconclusive"]),ok=new Set(["verify_completed","repair_completed"]);
 return `<details class="disclosure"><summary>Agent 执行过程（真实事件记录，技术详情）</summary><ol class="timeline" style="margin-top:12px">`+
  events.map(e=>{const type=e.type||e.event||"event";const cls=bad.has(type)?"bad":warn.has(type)?"warn":ok.has(type)?"ok":"";
   const data=e.data?esc(JSON.stringify(e.data).slice(0,220)):"";
   return `<li class="${cls}"><b>${esc(T("event",type)||type)}</b><div class="ts">${esc(e.ts||"")}</div><div class="hint">${data}</div></li>`}).join("")+
  `</ol><p class="hint">固定验收工作流由 Core 与授权服务执行；AI 分析方式负责解释，动态工具选择与计划调整属于后续 Agent 版本。</p></details>`;
}
function friendly(id,x){const known=FRIENDLY[id]||{};
 const feature=known.feature||FEATURE_NAMES[x.function]||x.function||"对应业务功能";
 return {
 feature,
 name:known.name||`${feature}边界行为的人为构造错误版本`,
 symptom:known.symptom||"该样本向目标函数注入一个受控错误，用于检验测试能否发现对应行为变化；原始变异算子见技术证据。",
 impact:known.impact||"该边界缺少有效断言保护，错误版本可能通过当前测试。",
 advice:known.advice||(d=>{const steps=d?.diagnosis?.explanation?.repair_steps;return Array.isArray(steps)&&steps.length?steps.join("；"):"查看原始断言与修复建议。"})(detailData),
 source:known.source||"人为构造变异样本（mutants/manifest.json），用于检验测试有效性。"}}
function matrixSectionHtml(){
 const ms=detailData.matrices||[];if(!ms.length)return "";
 if(!ms.some(m=>m.key===matrixState.key))matrixState.key=ms[0].key;
 const m=ms.find(x=>x.key===matrixState.key)||ms[0];
 const tabs=ms.length>1?`<div class="matrix-tabs" role="tablist" aria-label="验收轮次">${ms.map(x=>`<button role="tab" aria-selected="${x.key===matrixState.key}" class="tab-btn" onclick="switchMatrix('${esc(x.key)}')">${esc(x.label)}</button>`).join("")}</div>`:"";
 const filters=[["ALL","全部"],["LOST","丢失"],["GAINED","新增"],["RETAINED","保留"],["SURVIVED_BOTH","均漏检"],["INVALID","异常"]];
 return `<div class="layer"><div class="layer-h"><span class="idx">3</span><h3>具体问题：错误样本逐项对比</h3></div>
  <p class="hint">卡片默认显示业务含义；技术状态码与 pytest 断言在详情中展开。</p>${tabs}
  <div class="filters" role="group" aria-label="按变化类型筛选">
   ${filters.map(([k,l])=>`<button class="filter-btn" aria-pressed="${matrixState.filter===k}" onclick="setFilter('${k}')">${l} ${k==="ALL"?m.items.length:(m.counts?.[k]||0)}</button>`).join("")}
   <label class="hint" for="matrixSearch" style="margin:0">搜索</label>
   <input id="matrixSearch" class="matrix-search" type="search" value="${esc(matrixState.q)}" placeholder="名称、功能或样本编号" oninput="onSearch(this.value)"/>
  </div>
  <div id="matrixGrid" class="mutant-grid"></div><div id="matrixEvidence"></div></div>`;
}
function currentMatrix(){return(detailData.matrices||[]).find(x=>x.key===matrixState.key)||(detailData.matrices||[])[0]}
function switchMatrix(key){matrixState.key=key;matrixState.filter="ALL";matrixState.q="";evidenceToken++;
 const mount=$("matrixMount");if(mount)mount.innerHTML=matrixSectionHtml();renderGrid()}
function setFilter(k){matrixState.filter=k;renderGrid()}
function onSearch(q){matrixState.q=q;renderGrid()}
function renderGrid(){
 const grid=$("matrixGrid");if(!grid)return;const m=currentMatrix();if(!m){grid.innerHTML="";return}
 document.querySelectorAll(".filter-btn").forEach((b,i)=>{const keys=["ALL","LOST","GAINED","RETAINED","SURVIVED_BOTH","INVALID"];b.setAttribute("aria-pressed",keys[i]===matrixState.filter?"true":"false")});
 const q=matrixState.q.trim().toLowerCase();
 const items=m.items.filter(x=>{if(matrixState.filter!=="ALL"&&x.category!==matrixState.filter)return false;if(!q)return true;
  return [x.mutant_id,x.function,x.fault_description].join(" ").toLowerCase().includes(q)});
 if(!items.length){grid.innerHTML=`<p class="hint">当前筛选下有 0 个样本；本验收配置共 ${m.items.length} 个样本，切换筛选或清空搜索即可恢复。</p>`;return}
 grid.innerHTML=items.map(x=>{const f=friendly(x.mutant_id,x);const cat=T("category",x.category)||x.category;
  return `<button class="mutant-card ${esc(x.category)}" onclick="loadEvidence('${esc(m.key)}','${esc(x.mutant_id)}')" aria-label="查看 ${esc(x.mutant_id)} 详情">
   <div class="top"><span class="name">${esc(f.name)}</span><span class="pill ${({LOST:"red",GAINED:"green",RETAINED:"blue",SURVIVED_BOTH:"orange",INVALID:"gray"})[x.category]||"gray"}">${esc(cat)}</span></div>
   <div class="fn">${esc(f.feature)} · ${esc(x.mutant_id)}</div>
   <div class="states">修改前 ${esc(T("mutation_status",x.t0_status)||x.t0_status||"待补")} → 修改后 ${esc(T("mutation_status",x.t1_status)||x.t1_status||"待补")}</div>
   <div class="hint" style="margin-top:7px">查看详情与原始断言 →</div>
  </button>`}).join("");
}
async function loadEvidence(source,id){
 const token=++evidenceToken;const panel=$("matrixEvidence");if(panel)panel.innerHTML='<div class="evidence-pop"><p class="hint">正在读取 '+esc(id)+' 证据…</p></div>';
 try{
  const e=await api(`/api/runs/${encodeURIComponent(currentId)}/evidence/${encodeURIComponent(id)}?matrix=${encodeURIComponent(source)}`);
  if(token!==evidenceToken)return;
  const x=(currentMatrix()?.items||[]).find(i=>i.mutant_id===id)||{};const f=friendly(id,x);
  const t0=(e.t0_failure_evidence||[]).slice(0,4).join("\n"),t1=(e.t1_failure_evidence||[]).slice(0,4).join("\n");
  const empty=(side,status,text)=>text||(status==="KILLED"?"失败断言已记录，见原始输出。":status==="SURVIVED"?"断言全部通过；该错误版本通过了测试。":"证据待补，请查看运行日志与 JUnit 信息。");
  panel.innerHTML=`<div class="evidence-pop"><h4>${esc(id)} · ${esc(f.name)}</h4>
   <div class="kv">
    <div class="k">错误表现</div><div>${esc(f.symptom)}</div>
    <div class="k">触发输入</div><div><code>${esc(val(x.witness_input))}</code></div>
    <div class="k">正确行为</div><div><code>${esc(val(x.expected_original))}</code></div>
    <div class="k">人为构造错误行为</div><div><code>${esc(val(x.expected_mutant))}</code></div>
    <div class="k">业务影响</div><div>${esc(f.impact)}</div>
    <div class="k">建议修复</div><div>${esc(f.advice)}</div>
    <div class="k">样本来源</div><div class="hint">${esc(f.source)}</div>
    <div class="k">修改前 T0</div><div>${esc(T("mutation_status",e.t0_status)||e.t0_status)}；${esc(e.t0_tests??"—")} tests / ${esc(e.t0_failures??"—")} failures</div>
    <div class="k">修改后 T1</div><div>${esc(T("mutation_status",e.t1_status)||e.t1_status)}；${esc(e.t1_tests??"—")} tests / ${esc(e.t1_failures??"—")} failures</div>
   </div>
   <details class="disclosure"><summary>原始测试断言与技术信息</summary>
    <p class="hint">变异算子：<code>${esc(x.fault_description||"—")}</code>；样本编号：<code>${esc(id)}</code>；功能标识：<code>${esc(x.function||"—")}</code></p>
    <p class="hint">T0 断言输出</p><pre class="code">${esc(empty("t0",e.t0_status,t0))}</pre>
    <p class="hint">T1 断言输出</p><pre class="code">${esc(empty("t1",e.t1_status,t1))}</pre>
    ${(e.t0_junit_error||e.t1_junit_error)?`<p class="hint">JUnit 解析信息：${esc([e.t0_junit_error,e.t1_junit_error].filter(Boolean).join("；"))}</p>`:""}
   </details></div>`;
 }catch(err){if(token===evidenceToken&&panel)panel.innerHTML='<div class="evidence-pop verdict red"><h3>证据读取中断</h3><p>'+esc(err.message)+"</p></div>"}
}
function repairHtml(d){
 const t=d.task||{},g=d.diagnosis||{};
 const can=t.status==="AWAITING_REPAIR_AUTHORIZATION"&&(g.lost||[]).includes("M012");
 const rounds=d.rounds||[];
 let html="";
 if(can){
  html+=`<div class="layer"><div class="layer-h"><span class="idx">4</span><h3>修复方案确认与授权</h3></div>
  <div class="card" style="box-shadow:none;background:#fbfcff">
   <div class="kv">
    <div class="k">修复对象</div><div>S01 列表格式化测试中的 M012 二元列表连接词断言</div>
    <div class="k">修复目标</div><div>恢复 M012 错误检出，同时保留 M006–M009 新增边界用例</div>
    <div class="k">候选来源</div><div><span class="pill blue">${T("repair_source","builtin")}</span> fixtures/repairs/S01_M012_repaired_candidate.py</div>
    <div class="k">影响范围</div><div>仅替换修改后的测试 T1 候选；基准程序、T0、冻结变异集与 expected IDs 全程锁定</div>
    <div class="k">证据保留</div><div>授权记录、diff、派生 Manifest、pytest 输出与逐项结果写入 repairs/round_n/</div>
    <div class="k">复验范围</div><div>同一基准程序、同一 T0、同一冻结变异集与 expected IDs</div>
   </div>
   <label class="fld" for="repairFileSel">授权使用的修复候选</label>
   <select class="txt" id="repairFileSel">${repairCandidateOptions()}</select>
   <details class="disclosure"><summary>预览具体修改内容（Diff）</summary><pre class="code" id="repairDiffPreview">授权后将生成完整差异；当前候选为内置 S01 修复文件。</pre></details>
   <label class="checkrow"><input type="checkbox" id="authConfirm" onchange="document.getElementById('repairBtn').disabled=!this.checked"/><span>我已查看修复方案与影响范围，授权在本地执行该测试候选并进行同范围复验。</span></label>
   <label class="fld" for="authBy">授权人</label><input class="txt" id="authBy" value="web-local-user" style="max-width:280px"/>
   <label class="fld" for="authNote">授权说明</label><input class="txt" id="authNote" value="通过验收台授权恢复 M012 对应测试覆盖"/>
   <div style="margin-top:13px"><button class="btn primary" id="repairBtn" disabled onclick="repairRun()">授权并复跑（约 40–60 秒）</button>
   <span class="hint" id="repairHint" role="status"></span></div>
  </div></div>`;
 }
 if(rounds.length){
  html+=`<div class="layer"><div class="layer-h"><span class="idx">${can?"5":"4"}</span><h3>修复轮次与前后对比</h3></div>`+rounds.map(roundHtml).join("")+`</div>`;
 }
 return html;
}
function roundHtml(r){
 const x=r.result||{};const logs=r.logs||{};
 const initialScore=detailData.diagnosis?.mutation_score||detailData.core_result?.mutation_score||{};
 const repairedScore=x.mutation_score||{};
 const logBlocks=[["超时日志",logs.timeout],["错误输出 stderr",logs.stderr],["标准输出 stdout",logs.stdout]].filter(([,v])=>v&&v.trim())
  .map(([label,v])=>`<details class="disclosure"><summary>${label}</summary><pre class="code">${esc(v)}</pre><button class="btn sm" onclick="copyText(this.previousElementSibling.textContent)">复制日志</button></details>`).join("");
 return `<div class="disclosure" open style="margin-top:10px"><summary>第 ${esc(r.round)} 轮 · <span class="pill ${toneRepair(x.status)}">${esc(T("task_status",x.status)||x.status||"")}</span>
   <span class="pill ${x.core_exit_code===0?"green":"red"}">Core 退出码 ${esc(x.core_exit_code??"—")}</span></summary>
  <table class="compare"><thead><tr><th>指标</th><th>初始验收</th><th>第 ${esc(r.round)} 轮复验</th></tr></thead><tbody>
   <tr><td>修改前检出率 T0</td><td>${esc(pct(initialScore.t0))}</td><td>${esc(pct(repairedScore.t0??initialScore.t0))}</td></tr>
   <tr><td>修改后检出率 T1</td><td>${esc(pct(initialScore.t1))}</td><td>${esc(pct(repairedScore.t1))}</td></tr>
   <tr><td>验收结论</td><td>${esc(T("decision",detailData.core_result?.decision)||detailData.core_result?.decision||"—")}</td><td>${esc(T("decision",x.core_decision)||x.core_decision||"—")}</td></tr>
   <tr><td>丢失 Lost</td><td>${esc((detailData.diagnosis?.lost||[]).join(", ")||"—")}</td><td>${esc((x.lost||[]).join(", ")||"空")}</td></tr>
   <tr><td>新增 Gained</td><td>${esc((detailData.diagnosis?.gained||[]).length)}</td><td>${esc((x.gained||[]).length)}</td></tr>
   <tr><td>保留 Retained</td><td>${esc((detailData.diagnosis?.retained||[]).length)}</td><td>${esc((x.retained||[]).length)}</td></tr>
  </tbody></table>
  ${x.error?`<pre class="code">${esc(x.error)}</pre>`:""}
  ${r.summary?`<pre class="code">${esc(r.summary)}</pre>`:""}
  ${logBlocks}
  <details class="disclosure"><summary>具体修改内容 Diff</summary><pre class="code">${esc(r.diff||"")}</pre></details>
  <details class="disclosure"><summary>授权记录 JSON</summary><pre class="code">${esc(JSON.stringify(r.authorization||{},null,2))}</pre></details>
 </div>`;
}
function trajectoryHtml(d){
 const x=d.trajectory;if(!x)return "";
 const shortSha=v=>v?String(v).slice(0,10):"—";
 const nodes=(x.graph_nodes||[]).map(n=>`<span class="pill blue">${esc(n.node||"")}</span>`).join(" → ");
 const tools=(x.tool_calls||[]).slice(-20).map(s=>`<tr><td class="mono">${esc(s.name||"")}</td><td>${esc(s.status||"")}</td><td>${esc(s.duration_ms==null?"—":s.duration_ms+" ms")}</td><td>${esc(s.error_type||"")}</td></tr>`).join("");
 const byRound=arr=>Object.fromEntries((arr||[]).map(v=>[String(v.round??""),v]));
 const reviewByRound=byRound(x.reviews),approvalByRound=byRound(x.approvals),applyByRound=byRound(x.repair_applications);
 const repairs=(x.patches||[]).map(p=>{
  const key=String(p.round??"");
  const a=approvalByRound[key]||{};const rv=reviewByRound[key]||{};const r=applyByRound[key]||{};
  const gate=p.validation_ok===true?"门禁通过":(p.validation_ok===false?"门禁未通过":"未记录");
  const reviewer=rv.reviewer?`${esc(rv.reviewer)} · ${rv.approved?"通过":"未通过"}`:"未记录";
  return `<tr><td>${esc(p.round||"")}</td><td class="mono">${esc(shortSha(p.candidate_sha256))}</td><td>${gate}</td><td>${reviewer}</td><td>${esc(a.authorized_by||"未授权")}</td><td>${esc(r.core_decision||r.status||"—")}</td></tr>`;
 }).join("");
 const u=x.token_usage||{};
 return `<details class="disclosure" open><summary>Agent 轨迹：图节点、工具、补丁、审查与 Token</summary>
  <div class="metrics" style="margin:10px 0">
   <div class="metric"><div class="k">图节点事件</div><div class="v">${(x.graph_nodes||[]).length}</div></div>
   <div class="metric"><div class="k">工具 Span</div><div class="v">${(x.tool_calls||[]).length}</div></div>
   <div class="metric"><div class="k">模型 Span</div><div class="v">${(x.model_calls||[]).length}</div></div>
   <div class="metric"><div class="k">Token</div><div class="v">${esc(u.total_tokens??0)}</div></div>
   <div class="metric"><div class="k">修复轮次</div><div class="v">${esc(x.repair_rounds??0)}</div></div>
  </div>
  <div class="kv"><div class="k">节点路径</div><div>${nodes||"当前任务未产生 LangGraph 节点 span；下方保留旧工作流事件与授权修复审计。"}</div></div>
  ${tools?`<table class="compare"><thead><tr><th>工具</th><th>状态</th><th>耗时</th><th>错误类型</th></tr></thead><tbody>${tools}</tbody></table>`:"<p class='hint'>暂无统一 ToolRegistry span。</p>"}
  ${repairs?`<table class="compare"><thead><tr><th>轮次</th><th>候选哈希</th><th>补丁门禁</th><th>Reviewer</th><th>授权人</th><th>复验</th></tr></thead><tbody>${repairs}</tbody></table>`:""}
  <p class="hint">${esc(x.trace_coverage?.note||"")}</p>
 </details>`;
}
function evidenceLayerHtml(d){
 const t=d.task||{},c=d.core_result||{};
 const logs=d.core_logs||{};
 const blocks=[["超时日志",logs.timeout],["错误输出 stderr",logs.stderr],["标准输出 stdout",logs.stdout]].filter(([,v])=>v&&v.trim())
  .map(([label,v])=>`<details class="disclosure"><summary>${label}</summary><pre class="code">${esc(v)}</pre><button class="btn sm" onclick="copyText(this.previousElementSibling.textContent)">复制日志</button></details>`).join("");
 const pf=c.preflight?Object.entries(c.preflight).map(([s,p])=>`${s.toUpperCase()}：tests=${p.tests??"—"}，failures=${p.failures??"—"}，errors=${p.errors??"—"}，exit=${p.exit_code??"—"}`).join("；"):"";
 return `<div class="layer"><div class="layer-h"><span class="idx">5</span><h3>专业证据与技术状态</h3></div>
 <details class="disclosure"><summary>任务标识、配置与完整性</summary>
  <div class="kv">
   <div class="k">任务 ID</div><div class="mono">${esc(t.task_id)}</div>
   <div class="k">验收配置</div><div class="mono">${esc(t.manifest_path||"")}</div>
   <div class="k">Core 决策 / 退出码</div><div><code>${esc(c.decision||t.core_decision||"—")} / ${esc(c.exit_code??t.core_exit_code??"—")}</code></div>
   <div class="k">基线试跑</div><div>${esc(pf||"本任务未单独记录基线试跑")}</div>
   <div class="k">证据目录</div><div class="mono">${esc(t.task_dir||"")}</div>
  </div></details>
 ${trajectoryHtml(d)}
 ${blocks}
 <details class="disclosure"><summary>结构化 JSON 证据</summary><p class="hint">使用“导出 JSON 证据”下载完整 diagnosis、events、matrices 与轮次结果。</p></details>
 </div>`;
}
function actionsHtml(){
 const id=currentId;if(!id)return "";
 const t=detailData.task||{};
 return `<div class="layer"><div class="layer-h"><span class="idx">6</span><h3>报告与后续行动</h3></div>
 <div class="flow">
  <a class="btn sm" href="/api/runs/${encodeURIComponent(id)}/report?format=md">下载 Markdown 报告</a>
  <a class="btn sm" href="/api/runs/${encodeURIComponent(id)}/report?format=json">下载 JSON 证据</a>
  <button class="btn sm" onclick="copyFeedback()">复制修复工单</button>
  ${t.status==="FAILED"?'<button class="btn sm primary" id="retryDiagnoseBtn" onclick="retryDiagnose()">按原配置重试</button>':""}
  <button class="btn sm" onclick="showView('verify');diagnose()">按当前配置重新验收</button>
  <button class="btn sm" onclick="showView('runs')">查看全部任务</button>
 </div></div>`;
}
function renderDetailInto(container,compact){
 if(!container||!detailData)return;
 container.innerHTML=`<h2>${compact?"任务详情":"验收结果"} <span class="pill ${toneTask(detailData.task?.status)}">${esc(T("task_status",detailData.task?.status)||detailData.task?.status||"")}</span></h2>
  <p class="hint">${esc(detailData.task?.request||"本次按默认修改目标执行")}</p>
  <div class="layer"><div class="layer-h"><span class="idx">1</span><h3>业务结论</h3></div>${conclusionHtml(detailData)}${explanationHtml(detailData)}</div>
  ${timelineHtml(detailData)}
  <div class="layer"><div class="layer-h"><span class="idx">2</span><h3>核心指标</h3></div>${metricsHtml(detailData)}</div>
  <div id="matrixMount">${matrixSectionHtml()}</div>
  ${repairHtml(detailData)}
  ${evidenceLayerHtml(detailData)}
  ${actionsHtml()}`;
 renderGrid();
 const diff=$("repairDiffPreview");if(diff&&currentId){const round=(detailData.rounds||[])[0];diff.textContent=round?.diff||"授权后将在 repairs/round_1/repair.diff 生成完整差异；当前候选为内置 S01 修复文件。"}
}
async function copyText(text){try{await navigator.clipboard.writeText(text);toast("已复制到剪贴板")}catch(e){const ta=document.createElement("textarea");ta.value=text;document.body.appendChild(ta);ta.select();document.execCommand("copy");ta.remove();toast("已复制")}}
function copyFeedback(){const md=detailData?.repair_task_markdown||"";if(!md){toast("当前任务暂无修复工单",false);return}copyText(md)}

async function diagnose(){
 const btn=$("diagnoseBtn"),hint=$("formHint"),result=$("verifyResult");
 await withBusy(btn,"验收执行中，约 40–60 秒…",async()=>{
  hint.style.color="";hint.textContent="正在执行 Core 验收，任务状态会在左侧记录中自动刷新…";
  if(result)result.innerHTML='<h2>验收结果</h2><div class="empty-hint hint">Core 正在同一冻结范围内执行真实测试，请等待完成。</div>';
  try{
   const s=await submitDiagnosis({manifest:$("manifestInput").value,provider:$("providerSel").value,request:$("requestInput").value});
   hint.textContent="验收结束："+(T("task_status",s.status)||s.status);
   await loadRuns(s.task_id);showView("verify");
  }catch(e){hint.textContent="";if(result)result.innerHTML="";toast(e.message,false)}
 });
}
async function retryDiagnose(){
 const t=detailData?.task;
 if(!t){toast("当前任务缺少可重试的配置",false);return}
 showView("verify");
 $("manifestInput").value=t.manifest_path||DEFAULT_MANIFEST;
 $("providerSel").value=["deterministic","deepseek"].includes(t.provider)?t.provider:"deterministic";
 $("requestInput").value=t.request||"";
 await diagnose();
}
async function preflightOnly(){await simpleCheck($("advPreflightBtn"),"正在检查配置完整性…","/api/preflight",{manifest:$("manifestInput").value},"配置完整性检查通过")}
async function runtimeOnly(){await simpleCheck($("advRuntimeBtn"),"正在基准程序上试跑 T0/T1…","/api/runtime-preflight",{manifest:$("manifestInput").value},"基线试跑通过")}
async function simpleCheck(btn,pending,path,body,okMsg){
 const hint=$("formHint");
 await withBusy(btn,pending,async()=>{try{const r=await api(path,{method:"POST",body:JSON.stringify(body)});
  if(r.ok===false)throw new Error((r.failures||[]).join("；")||"检查发现待修正项");
  hint.style.color="var(--ok)";hint.textContent=okMsg+(r.checked?`（${r.checked} 项）`:"")+(r.checks?` T0=${r.checks.t0?.tests??"—"}，T1=${r.checks.t1?.tests??"—"}`:"");
 }catch(e){hint.style.color="var(--bad)";hint.textContent="检查中断："+e.message}});
}
function setGuided(states){$("guidedProgress").innerHTML=["配置完整性","基线试跑","S01 真实验收"].map((l,i)=>`<div class="pstep ${states[i]||""}"><span class="dot">${states[i]==="done"?"✓":i+1}</span>${l}${states[i]==="active"?"…":""}</div>`).join("")}
async function runGuided(){
 const btn=$("guidedBtn");const out=$("guidedResult");
 await withBusy(btn,"一键体验执行中…",async()=>{
  try{
   setGuided(["active"]);
   const pf=await api("/api/preflight",{method:"POST",body:JSON.stringify({manifest:"results/verification_manifests/S01_natural_list.json"})});
   if(!pf.ok)throw new Error("配置完整性："+(pf.failures||[]).join("；"));
   setGuided(["done","active"]);
   const rt=await api("/api/runtime-preflight",{method:"POST",body:JSON.stringify({manifest:"results/verification_manifests/S01_natural_list.json"})});
   if(!rt.ok)throw new Error("基线试跑发现待修正项");
   setGuided(["done","done","active"]);
   const s=await submitDiagnosis({manifest:DEFAULT_MANIFEST,provider:"deterministic",request:"一键体验：确认列表测试维护后 M012 检出能力"});
   setGuided(["done","done","done"]);
   out.innerHTML=`<div class="verdict ${toneDecision(s.core_decision)}"><h3>${esc(T("decision",s.core_decision)||s.core_decision||"验收结束")}</h3><p>任务 ${esc(s.task_id)} 已生成，正在打开六层结果页。</p></div>`;
   await loadRuns(s.task_id);showView("verify");
  }catch(e){setGuided(["fail"]);out.innerHTML='<div class="verdict red"><h3>一键体验中断</h3><p>'+esc(e.message)+"</p><p class='hint'>可切换到“质量验收”使用高级检查查看日志。</p></div>"}
 });
}
async function repairRun(){
 const btn=$("repairBtn");
 await withBusy(btn,"修复复验中，约 40–60 秒…",async()=>{
  $("repairHint").textContent="正在授权范围内复跑同一验收契约，任务状态会自动刷新…";
  startRunListPolling();
  try{
   const r=await api(`/api/runs/${encodeURIComponent(currentId)}/repair`,{method:"POST",body:JSON.stringify({authorized_by:$("authBy").value,authorization_note:$("authNote").value,authorize:true,repaired_file:$("repairFileSel")?.value||DEFAULT_REPAIR_FILE})});
   $("repairHint").textContent="复验结束："+(T("task_status",r.status)||r.status);
   toast(r.status==="REPAIR_VERIFIED"?"修复复验完成，丢失集合为空。":"修复轮结束："+r.status,r.status==="REPAIR_VERIFIED");
   await selectRun(currentId);
  }catch(e){$("repairHint").textContent="";toast(e.message,false)}
  finally{stopRunListPolling()}
 });
}
function startTutorial(){[1,2,3,4].forEach(i=>$("tstep"+i)?.classList.remove("active"));$("tstep1")?.classList.add("done")}
let jobs=[],jobTimer=null,jobStream=null,jobStreamTask=null,jobEvents=[];
function toneJob(s){return s==="SUCCEEDED"?"green":["FAILED","CANCELLED","INTERRUPTED"].includes(s)?"red":s==="RUNNING"?"blue":"gray"}
async function loadJobs(){try{jobs=(await api("/api/jobs")).jobs||[];renderJobs()}catch(e){toast("读取后台任务失败："+e.message,false)}}
function renderJobs(){
 const box=$("jobList");if(!box)return;
 if(!jobs.length){box.innerHTML='<p class="hint">还没有后台任务。填写验收配置后点击“后台运行验收”。</p>';return}
 box.innerHTML=jobs.map(j=>`<button class="run-item" onclick="watchJob('${esc(j.job_id)}')">
  <div class="id">${esc(j.job_id)}</div>
  <div class="meta"><span class="pill ${toneJob(j.status)}">${esc(j.status)}</span><span>${esc(j.kind)}</span></div>
  <div class="meta"><span>验收任务：${esc(j.task_id||"—")}</span><span>${esc((j.created_at||"").replace("T"," ").slice(0,16))}</span></div>
 </button>`).join("");
}
async function submitJob(){
 const manifest=(($("jobManifest")&&$("jobManifest").value)||DEFAULT_MANIFEST).trim();
 const body={manifest,request:(($("jobRequest")&&$("jobRequest").value)||"后台验收任务").trim(),provider:"deterministic",timeout_s:300};
 const key=(($("jobIdem")&&$("jobIdem").value)||"").trim();if(key)body.idempotency_key=key;
 try{
  const job=await api("/api/jobs",{method:"POST",body:JSON.stringify(body)});
  toast(job.reused?"同一幂等键已存在，复用原后台任务":"后台任务已提交",true);
  await loadJobs();watchJob(job.job_id);
 }catch(e){toast("提交失败："+e.message,false)}
}
async function resumeJob(jobId){
 try{
  const job=await api("/api/jobs/"+encodeURIComponent(jobId)+"/resume",{method:"POST",body:JSON.stringify({reason:"从页面重新入队"})});
  toast("已重新入队："+job.job_id,true);
  await loadJobs();await watchJob(job.job_id);
 }catch(e){toast("续跑失败："+e.message,false)}
}
function stopJobWatch(){if(jobTimer){clearInterval(jobTimer);jobTimer=null}if(jobStream){jobStream.close();jobStream=null}jobStreamTask=null}
function attachTaskStream(taskId){
 if(jobStreamTask===taskId&&jobStream)return;
 if(jobStream){jobStream.close();jobStream=null}
 jobStreamTask=taskId;jobEvents=[];renderJobEvents();
 try{
  const src=new EventSource("/api/streams/tasks/"+encodeURIComponent(taskId)+"?timeout_s=20");
  jobStream=src;
  src.onmessage=ev=>{try{const frame=JSON.parse(ev.data);jobEvents.push(frame.event);if(jobEvents.length>40)jobEvents.shift();renderJobEvents()}catch(e){}};
  src.addEventListener("end",()=>{src.close();if(jobStream===src)jobStream=null});
  src.onerror=()=>{src.close();if(jobStream===src)jobStream=null};
 }catch(e){jobStream=null}
}
function renderJobEvents(){
 const box=$("jobEvents");if(!box)return;
 box.innerHTML=jobEvents.length?jobEvents.map(e=>{const raw=JSON.stringify(e.data||{});const body=raw.length>140?raw.slice(0,140)+"…":raw;return `<li><code>${esc(e.type)}</code> ${esc(body)}</li>`}).join(""):'<li>等待事件…</li>';
}
async function watchJob(jobId){
 const box=$("jobDetail");if(!box)return;
 stopJobWatch();
 box.innerHTML='<p class="hint">正在读取后台任务…</p>';
 const tick=async()=>{
  try{
   const job=await api("/api/jobs/"+encodeURIComponent(jobId));
   box.innerHTML=`<div class="kv"><div><span class="k">任务编号</span><span class="v">${esc(job.job_id)}</span></div>
    <div><span class="k">状态</span><span class="v"><span class="pill ${toneJob(job.status)}">${esc(job.status)}</span></span></div>
    <div><span class="k">关联验收任务</span><span class="v">${job.task_id?`<a href="#runs" onclick="selectRun('${esc(job.task_id)}')">${esc(job.task_id)}</a>`:"—"}</span></div>
    <div><span class="k">幂等键</span><span class="v">${esc(job.idempotency_key||"—")}</span></div>
    <div><span class="k">开始 / 结束</span><span class="v">${esc((job.started_at||"—").slice(11,19))} / ${esc((job.finished_at||"—").slice(11,19))}</span></div>
    <div><span class="k">验收任务状态</span><span class="v">${esc(T("task_status",job.note)||job.note||job.error||"—")}</span></div>
    ${job.resumed_from?`<div><span class="k">续跑来源</span><span class="v">${esc(job.resumed_from)}（第 ${esc(String(job.resume_count||1))} 次续跑）</span></div>`:""}</div>
    ${["FAILED","CANCELLED","INTERRUPTED"].includes(job.status)?`<div style="margin-top:12px"><button class="btn" onclick="resumeJob('${esc(job.job_id)}')">重新入队（续跑）</button><span class="hint" style="margin-left:10px">以原配置重新执行一次，生成新的任务编号并记录续跑来源。</span></div>`:""}`;
   if(job.task_id)attachTaskStream(job.task_id);
   if(["SUCCEEDED","FAILED","CANCELLED","INTERRUPTED"].includes(job.status)){if(jobTimer){clearInterval(jobTimer);jobTimer=null}loadJobs().catch(()=>{});loadRuns().catch(()=>{})}
  }catch(e){box.innerHTML='<p class="hint">读取失败：'+esc(e.message)+'</p>';if(jobTimer){clearInterval(jobTimer);jobTimer=null}}
 };
 await tick();
 if(!jobTimer)jobTimer=setInterval(tick,1500);
}
let evalSuites=[],evalReport=null;
const fmtEval=v=>typeof v==="string"?v:JSON.stringify(v);
async function loadEvalSuites(){
 try{
  const data=await api("/api/eval/cases");evalSuites=data.cases||[];
  const sel=$("evalSuite");if(!sel)return;
  sel.innerHTML=evalSuites.map(s=>`<option value="${esc(s.path)}">${esc(s.path)} · 路由 ${s.route_cases} 条 / 轨迹 ${s.trajectory_cases} 条</option>`).join("");
 }catch(e){toast(e.message,false)}
}
async function runEval(){
 const btn=$("runEvalBtn"),verdict=$("evalVerdict");
 const sel=$("evalSuite");const casePath=sel?sel.value:"";
 if(btn){btn.disabled=true}
 if(verdict)verdict.textContent="正在运行离线评测，通常不到一秒…";
 try{
  evalReport=await api("/api/eval/run",{method:"POST",body:JSON.stringify({case_path:casePath})});
  renderEval();
 }catch(e){if(verdict)verdict.textContent="评测失败："+e.message;toast(e.message,false)}
 finally{if(btn)btn.disabled=false}
}
function renderEval(){
 const r=evalReport,verdict=$("evalVerdict"),metrics=$("evalMetrics"),box=$("evalCases");
 if(!r||!metrics||!box)return;
 const route=r.route||{},traj=r.trajectory||{},safety=r.tool_safety||{};
 metrics.innerHTML=[
  `<div class="metric"><div class="k">路由用例</div><div class="v">${route.passed||0}/${route.total||0}</div></div>`,
  `<div class="metric"><div class="k">轨迹策略</div><div class="v">${traj.passed||0}/${traj.total||0}</div></div>`,
  `<div class="metric"><div class="k">工具安全</div><div class="v" style="color:${safety.passed?"var(--ok)":"var(--bad)"}">${safety.passed?"通过":"失败"}</div></div>`,
  `<div class="metric"><div class="k">用例总数</div><div class="v">${(r.cases||[]).length}</div></div>`
 ].join("");
 const rows=(r.cases||[]).map(c=>`<tr><td>${esc(c.id||"")}</td><td style="white-space:nowrap">${c.kind==="route"?"路由":"轨迹"}</td><td>${esc(c.title||"")}</td><td><span class="pill ${c.passed?"green":"red"}">${c.passed?"通过":"失败"}</span></td><td><code>${esc(fmtEval(c.actual))}</code></td><td>${c.passed?"":esc((c.reasons||[]).join("；"))}</td></tr>`).join("");
 box.innerHTML=rows?`<table class="compare"><thead><tr><th>用例</th><th>类型</th><th>说明</th><th>结果</th><th>实际</th><th>原因</th></tr></thead><tbody>${rows}</tbody></table>`:"<p class='hint'>本次没有用例。</p>";
 if(verdict)verdict.textContent=`结果：${r.all_passed?"全部通过":"存在失败"}｜用例 ${(r.cases||[]).length} 条｜文件 ${r.case_path}｜生成于 ${r.generated_at}。${r.evidence_note||""}`;
}
const VIEWS=["home","quick","verify","runs","jobs","eval","about"];
function routeFromHash(){const h=(location.hash||"#home").slice(1).split("?")[0];return VIEWS.includes(h)?h:"home"}
window.addEventListener("hashchange",()=>showView(routeFromHash(),{fromHash:true}));
async function loadManifests(){
 try{
  const data=await api("/api/manifests");const ms=data.manifests||[];
  const list=$("manifestOptions");if(!list)return;
  list.innerHTML=ms.map(m=>`<option value="${esc(m.path)}">${esc(m.function||m.name)} · ${m.expected_count} 个样本 · ${m.source==="uploaded"?"本地上传":"版本化"}</option>`).join("");
  const input=$("manifestInput"),hint=$("manifestHint");
  const update=()=>{const m=ms.find(x=>x.path===input.value.trim());
   if(m&&hint)hint.textContent=`${m.function||m.name}：${m.expected_count} 个冻结样本，T0/T1 绑定${m.has_t0&&m.has_t1?"完整":"待核对"}。${m.note||""}`;
  };
  if(input&&!input.dataset.bound){input.addEventListener("change",update);input.dataset.bound="1"}
  update();
 }catch(e){/* 手动路径仍可使用 */}
}
async function uploadManifest(){
 const fileInput=$("manifestFile"),btn=$("uploadManifestBtn"),hint=$("manifestHint");
 const file=fileInput?.files?.[0];
 if(!file){toast("请先选择 .json 格式的 Manifest 文件",false);return}
 if(file.size>900000){toast("当前上传上限约 900KB，请先精简 Manifest",false);return}
 const old=btn.textContent;btn.disabled=true;btn.textContent="上传校验中…";
 try{
  const content=await file.text();
  const r=await api("/api/manifests/upload",{method:"POST",body:JSON.stringify({filename:file.name,content})});
  await loadManifests();
  const input=$("manifestInput");input.value=r.manifest.path;
  input.dispatchEvent(new Event("change"));
  if(hint)hint.textContent=`已上传 ${r.manifest.name}：${r.manifest.expected_count} 个样本；执行前请先做配置完整性检查。`;
  fileInput.value="";
  toast("Manifest 已上传并选中");
 }catch(e){toast(e.message,false)}
 finally{btn.disabled=false;btn.textContent=old}
}
async function loadRepairCandidates(){
 try{const data=await api("/api/repair-candidates");repairCandidates=data.candidates||[]}
 catch(e){repairCandidates=[]}
}
document.querySelector(".navtabs").addEventListener("keydown",e=>{
 const tabs=[...document.querySelectorAll(".navtabs [role=tab]")];
 const i=tabs.indexOf(document.activeElement);
 if(i<0)return;
 let j=i;
 if(e.key==="ArrowRight")j=(i+1)%tabs.length;
 else if(e.key==="ArrowLeft")j=(i-1+tabs.length)%tabs.length;
 else if(e.key==="Home")j=0;
 else if(e.key==="End")j=tabs.length-1;
 else return;
 e.preventDefault();tabs[j].focus();tabs[j].click();
});
(async function init(){
 await Promise.all([loadTerms(),loadManifests(),loadRepairCandidates()]);
 try{
  await loadRuns();
  const params=new URLSearchParams(location.search);
  const task=params.get("task");
  if(task&&runs.some(x=>x.task_id===task)){await selectRun(task)}
  else if(["verify","runs"].includes(routeFromHash())&&runs.length){await selectRun(runs[0].task_id)}
 }catch(e){toast(e.message,false)}
 showView(routeFromHash());
})();
</script>
</body></html>
"""
