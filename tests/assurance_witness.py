"""Independent synthetic inputs for decision-function mutation testing. No original tests imported."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
import subprocess

root=Path.cwd()
sys.path.insert(0,str(root))
case=sys.argv[1]
out=Path(sys.argv[2]);out.mkdir(exist_ok=True,parents=True)
if case in ['lost','offset','empty','missing']:
    from oracle_guard.compare import compare_kill_sets
    k,s='KILLED','SURVIVED'
    a,b,e={
        'lost':({'a':k,'b':k},{'a':s,'b':k},['a','b']),
        'offset':({'a':k,'b':s},{'a':s,'b':k},['a','b']),
        'empty':({'a':s},{'a':s},['a']),
        'missing':({'a':k,'b':s},{'a':k},['a','b'])
    }[case]
    value=compare_kill_sets(a,b,expected_ids=e).decision
elif case in ['error','timeout','exit']:
    from oracle_guard.runner import run_suite,RunSpec
    test=out/'suite.py';base=out/'tiny.py'
    base.write_text('def f(x):\n    return x\n')
    test.write_text('from tiny import f\ndef test_identity():\n    assert f(1)==1\n')
    def child(*args,**kwargs):
        if case=='timeout': raise subprocess.TimeoutExpired('pytest',1)
        tag='error' if case=='error' else 'failure'
        msg='ValueError: bad' if case=='error' else 'AssertionError: assert 1 == 2'
        xml=f'<testsuite tests="1" errors="{int(case=="error")}" failures="{int(case!="error")}"><testcase name="fixture"><{tag} message="{msg}"/></testcase></testsuite>'
        (Path(kwargs['cwd'])/'junit.xml').write_text(xml)
        return SimpleNamespace(stdout='',stderr='',returncode=1 if case=='error' else 3)
    with patch('oracle_guard.runner.subprocess.run',child):
        value=run_suite(RunSpec(base,'f',test,out/'child')).status
elif case=='preflight':
    from oracle_guard.verify_cmd import _preflight
    r=SimpleNamespace(status='SURVIVED',tests=2,failures=0,errors=0,skipped=1,exit_code=0,node_ids=['a','b'],stdout='',stderr='',junit_bytes=b'')
    value=_preflight('partial_skip',r,out)[0]
elif case=='hash':
    from oracle_guard.integrity import IntegrityReport,_check_file_hash
    (out/'toy.py').write_bytes(b'ab');rep=IntegrityReport(True)
    _check_file_hash(out,'toy.py','0'*64,'t0',rep,2);value=rep.ok
elif case in ['fixed','anomaly']:
    from oracle_guard.search import AdaptiveSearch,SearchConfig
    s=AdaptiveSearch(root/'fixtures/baselines/ordinal_base.py','ordinal',root/'fixtures/t0/test_ordinal_t0.py',root/'fixtures/cases/ordinal_weakened_llm.py',root/'mutants/manifest.json',object(),out,SearchConfig(max_rounds=0,mode='experiment'))
    s._preflight=lambda:True
    s._fixed=lambda:'REGRESSION' if case=='fixed' else 'NO_OBSERVED_REGRESSION'
    if case=='anomaly':s.execution_anomalies=s.valid_executions=1
    value=s.run().decision
print(json.dumps(value))
