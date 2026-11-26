"""Use a fresh evidence directory each time. All test subprocesses use sys.executable."""
import ast, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
from xml.etree import ElementTree as ET
ROOT=Path(__file__).resolve().parent
LAB=ROOT/'lab'
CASE=LAB/'shipping_case'
OUT=ROOT/(sys.argv[1] if len(sys.argv)>1 else 'evidence')
OUT.mkdir(exist_ok=False)
env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTHONPATH='')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
for path,h in json.loads((CASE/'freeze.json').read_text('utf8'))['files'].items():
    assert sha(CASE/path)==h
for path,h in json.loads((ROOT/'inputs/input-sha256.json').read_text('utf8')).items():
    assert sha(ROOT/'inputs'/path)==h
def run(folder, name, cwd, args, stdin=None, extra=None):
    folder.mkdir(exist_ok=True,parents=True)
    start=time.monotonic()
    cmd=[sys.executable,*map(str,args)]
    result=subprocess.run(cmd,cwd=cwd,env=env|(extra or {}),input=stdin.encode() if stdin else None,capture_output=True,timeout=300)
    (folder/(name+'.stdout')).write_bytes(result.stdout)
    (folder/(name+'.stderr')).write_bytes(result.stderr)
    save(folder/(name+'.json'),dict(argv=cmd,cwd=str(cwd),stdin=stdin,exit=result.returncode,seconds=time.monotonic()-start))
    return result.returncode
og=OUT/'oracle'
manifest=og/'manifest.json'
run(og,'freeze',LAB,['-m','oracle_guard','freeze','--baseline',CASE/'shipping.py','--function','calculate_shipping','--old-tests',CASE/'t0.py','--new-tests',CASE/'t1.py','--mutants',CASE/'mutants.json','--out',manifest])
run(og,'check',LAB,['-m','oracle_guard','check-manifest',manifest])
run(og,'verify',LAB,['-m','oracle_guard','verify','--manifest',manifest,'--out',og/'run'])
raw=OUT/'pytest'
stats={}
def cases(path):
    suite=ET.parse(path).find('.//testsuite')
    return {k:int(suite.get(k,0)) for k in ('tests','failures','errors','skipped')}
for version,suite in [('v1','v1'),('v2','v2'),('v2','v1'),('v1','v2')]:
    folder=raw/(version+'-'+suite)
    folder.mkdir(parents=True)
    inp=ROOT/'inputs'
    for name in ('shipping.py','main.py'):
        shutil.copyfile(inp/version/name,folder/name)
    shutil.copyfile(inp/suite/'tests/test_shipping.py',folder/'test_shipping.py')
    run(folder,'coverage-run',folder,['-m','coverage','run','--branch','--source=shipping','-m','pytest','-q','-p','no:cacheprovider','--junitxml=junit.xml','test_shipping.py'])
    run(folder,'coverage-json',folder,['-m','coverage','json','-o','coverage.json'])
    stats[folder.name]=dict(cases=cases(folder/'junit.xml'),coverage=json.loads((folder/'coverage.json').read_text())['totals'])
    if version==suite:
        run(folder,'cli',folder,['main.py'],'99\n5.1\nremote\ny\ny\ny\n199\n1\nlocal\nn\ny\nn\n')
save(OUT/'coverage-summary.json',stats)
base=(CASE/'shipping.py').read_text('utf8')
function=ast.get_source_segment(base,next(n for n in ast.parse(base).body if getattr(n,'name','')=='calculate_shipping'))
matrix=[]
for rec in json.loads((CASE/'mutants.json').read_text('utf8'))['records']:
    row={}
    for i,v in enumerate(('v1','v2')):
        folder=raw/(rec['mutant_id']+'-t'+str(i))
        folder.mkdir()
        (folder/'shipping.py').write_text(base.replace(function,rec['replacement_code']),'utf8')
        shutil.copyfile(ROOT/'inputs'/v/'tests/test_shipping.py',folder/'test_shipping.py')
        rc=run(folder,'run',folder,['-m','pytest','-q','-p','no:cacheprovider','--junitxml=junit.xml','test_shipping.py'])
        counts=cases(folder/'junit.xml')
        failed=[n.attrib['name'] for n in ET.parse(folder/'junit.xml').iter('testcase') if n.find('failure') is not None]
        row['t'+str(i)]={'exit':rc,**counts,'failed':failed}
    matrix.append({'id':rec['mutant_id'],**row})
save(OUT/'pytest-matrix.json',matrix)
