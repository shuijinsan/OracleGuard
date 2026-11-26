"""Run from any directory with Python 3.13. Creates a new frozen campaign."""
from pathlib import Path
from decimal import Decimal, localcontext, InvalidOperation
from fractions import Fraction
from itertools import product
from math import ceil
import ast, hashlib, inspect, json, shutil
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
LAB = ROOT / 'lab'
DATA = LAB / 'shipping_case'
DATA.mkdir(exist_ok=False)
def save(name, obj):
    (DATA/name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), 'utf8')
def load_module(source):
    ns = {}
    exec(compile(source, 'shipping.py', 'exec'), ns)
    return ns['calculate_shipping']
def observe(fn, args):
    with localcontext() as ctx:
        ctx.clear_flags()
        try:
            result = fn(*args)
            return [type(result).__name__, str(result), bool(ctx.flags[InvalidOperation])]
        except Exception as exc:
            return [type(exc).__name__, str(exc), bool(ctx.flags[InvalidOperation])]
def oracle(a,w,r,m,e):
    weight = Fraction(str(w))
    extra = 0 if weight<=1 else 5 if weight<=3 else 12+4*max(0,ceil(weight)-5)
    fee = ({'local':6,'remote':18,'domestic':10}[r]+extra)*(80 if m else 100)
    if r!='remote' and Fraction(str(a)) >= (99 if m else 199):
        fee=0
    cents=fee+800*e
    return f'{cents//100}.{cents%100:02}'
variants = [(ROOT/'inputs'/v/'shipping.py').read_text('utf8') for v in ('v1','v2')]
funcs = list(map(load_module, variants))
audit = []
for args in product([0,'98.999',99,'198.999',199,250],['.1',1,'1.01',3,'3.01',5,'5.01',6,'6.01'],['local','domestic','remote'],[False,True],[False,True]):
    expected=['Decimal',oracle(*args),False]
    audit.append(dict(args=args,expected=expected,observed=[observe(f,args) for f in funcs]))
for idx,values in enumerate([[-1,None,'','abc','NaN','Infinity',True],[0,-1,None,'','abc','NaN','Infinity',True],['LOCAL',None],[1,None],[0,None]]):
    for value in values:
        args=[0,1,'local',False,False]
        args[idx]=value
        audit.append(dict(args=args,expected=['ValueError','field-specific',False],observed=[observe(f,args) for f in funcs]))
save('spec-audit.json',dict(signatures=[str(inspect.signature(f)) for f in funcs],cases=audit))
assert all(o['observed'][1]==o['expected'] if o['expected'][0]=='Decimal' else o['observed'][1][0]=='ValueError' and not o['observed'][1][2] for o in audit)
# Choose the implementation satisfying the state-independence clause as P.
for dest,src in [('shipping.py','v2/shipping.py'),('t0.py','v1/tests/test_shipping.py'),('t1.py','v2/tests/test_shipping.py')]:
    shutil.copyfile(ROOT/'inputs'/src, DATA/dest)
source=variants[1]
node=next(n for n in ast.parse(source).body if getattr(n,'name','')=='calculate_shipping')
original=ast.get_source_segment(source,node)
# Each entry defines a distinct business mistake and an independent witness.
design=[]
def add(desc,old,new,args,expected):
    design.append((desc,old,new,args,expected))
for region,fee in [('local',6),('domestic',10),('remote',18)]:
    add(region+' rate +1','BASE_FEES[region]',f'(BASE_FEES[region] + int(region == "{region}"))',[0,1,region],f'{fee}.00')
for boundary,bump in [(1,5),(3,7),(5,4)]:
    add(f'apply next tier at {boundary}kg','_weight_surcharge(weight)',f'(_weight_surcharge(weight) + {bump} * (weight == {boundary}))',[0,boundary,'local'],oracle(0,boundary,'local',False,False))
add('discard fractional excess kg','_weight_surcharge(weight)','_weight_surcharge(int(weight) if weight > 5 else weight)',[0,'5.1','local'],'22.00')
for member,threshold in [(True,99),(False,199)]:
    add(f'exclude exact threshold {threshold}','amount < free_threshold',f'(amount < free_threshold or (is_member == {member} and amount == free_threshold))',[threshold,1,'local',member],'0.00')
add('grant remote free shipping','region == "remote" or amount < free_threshold','amount < free_threshold',[250,1,'remote'],'18.00')
add('discount base only','regular_yuan * (80 if is_member else 100)','regular_yuan * 100 - (20 * BASE_FEES[region] if is_member else 0)',[0,2,'local',True],'8.80')
add('discount express fee','total_cents += EXPRESS_FEE_CENTS','total_cents += 640 if is_member else EXPRESS_FEE_CENTS',[0,1,'local',True,True],'12.80')
add('waive express with regular fee','if is_express:', 'if is_express and total_cents:',[250,1,'local',False,True],'8.00')
for field,validator,default in [('order_amount','validate_amount',0),('weight','validate_weight',1)]:
    for sentinel in [None,'']:
        args=[10,2,'local']
        args[int(field=='weight')]=sentinel
        cond=f'{field} is None' if sentinel is None else f'{field} == ""'
        add(f'{field} defaults for {sentinel!r}',f'{validator}({field})',f'{validator}({default} if {cond} else {field})',args,'ValueError')
records=[]
for i,(desc,old,new,args,expected) in enumerate(design,1):
    assert original.count(old)==1
    code=original.replace(old,new)
    p=observe(funcs[1],args)
    m=observe(load_module(source.replace(original,code)),args)
    assert (p[0]=='ValueError' if expected=='ValueError' else p[:2]==['Decimal',expected]) and p[:2]!=m[:2]
    records.append(dict(mutant_id=f'M{i:02}',function='calculate_shipping',status='valid',description=desc,edit=[old,new],replacement_code=code,witness=dict(args=args,expected=expected,P=p,M=m)))
save('mutants.json',dict(records=records))
save('freeze.json',dict(utc=datetime.now(timezone.utc).isoformat(),files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in DATA.iterdir() if p.is_file()},gate='Both suites must pass P. Coverage gate compares covered line and branch fractions separately on P. Score gate requires nondecrease. OracleGuard uses native verify. Independent pytest compares every pair.'))
