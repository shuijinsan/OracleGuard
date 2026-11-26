from pathlib import Path
import hashlib, json, sys
from xml.etree import ElementTree as ET
root=Path(__file__).resolve().parent
out=root/(sys.argv[1] if len(sys.argv)>1 else 'evidence')
read=lambda path:json.loads(path.read_text('utf8'))
native=read(out/'oracle/run/verify_result.json')
raw=read(out/'pytest-matrix.json')
keys=[set(),set()]
ids={r['id'] for r in raw}
assert ids==set(native['expected_mutant_ids']) and len(raw)==len(ids)
events={r['mutant_id']:r for r in native['events']}
for row in raw:
    for i,n in enumerate((48,42)):
        suite='t'+str(i)
        r=row[suite]
        assert r['tests']==n and not r['errors'] and not r['skipped']
        if r['exit']==1 and r['failures']:
            keys[i].add(row['id'])
            for failure in ET.parse(out/'pytest'/(row['id']+'-'+suite)/'junit.xml').iter('failure'):
                assert failure.get('message','').lower().startswith(('assert ', 'assertionerror: assert ', 'failed: did not raise'))
            expected='KILLED'
        else:
            assert r['exit']==0 and not r['failures']
            expected='SURVIVED'
        assert events[row['id']][suite]==expected
k0,k1=keys
sets=dict(K0=sorted(k0),K1=sorted(k1),lost=sorted(k0-k1),gained=sorted(k1-k0),retained=sorted(k1&k0))
assert all(native[k]==sets[k] for k in ('lost','gained','retained'))
assert native['decision']==('REGRESSION' if sets['lost'] else 'NO_OBSERVED_REGRESSION')
for name in ['v1-v1','v2-v2']:
    log=(out/'pytest'/name/'cli.stdout').read_text('utf8')
    assert '35.20' in log and '8.00' in log and '已退出' in log and read(out/'pytest'/name/'cli.json')['exit']==0
(out/'sets.json').write_text(json.dumps(sets,indent=2),'utf8')
print('34 independent observations agree')
