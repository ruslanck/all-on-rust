#!/usr/bin/env python3
"""Compare a bounded calendar-month addition against python-dateutil 4.0.0."""
import argparse
import calendar
import importlib.metadata as meta
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--converter', type=Path, default=HERE.parent/'py2rust.py')
parser.add_argument('--rustc', default='rustc')
args=parser.parse_args()
converter=args.converter.resolve()
assert sys.version_info[:3]==(3,12,16)
assert meta.version('python-dateutil')=='4.0.0'
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
def ok(p):
    assert not p.returncode,(p.returncode,p.stdout,p.stderr)
    return p

decl='from datetime import date as D\nfrom dateutil.relativedelta import relativedelta as R\n'
def expr(value, delta='R(months=1)'):
    return f'(D.fromisoformat({value!r}) + {delta}).isoformat()'
values=[]
for year in (1,4,99,100,399,400,1582,1899,1900,1999,2000,2023,2024,2100,2400,9998,9999):
    for month in range(1,13 if year<9999 else 12):
        for day in sorted({1,28,calendar.monthrange(year,month)[1]}):
            values.append(f'{year:04}-{month:02}-{day:02}')
fixtures=[decl+''.join(f'print({expr(v)})\n' for v in values[i:i+100]) for i in range(0,len(values),100)]
fixtures += [decl+'''import datetime
import datetime as dt
import dateutil.relativedelta
import dateutil.relativedelta as M
from dateutil import relativedelta as RM
from dateutil.relativedelta import relativedelta

def next_date() -> str:
    return (D.fromisoformat('2024-01-31') + R(months=1)).isoformat()
print(next_date(), len(next_date()), bool(next_date()))
print((datetime.date.fromisoformat('2023-01-31') + dateutil.relativedelta.relativedelta(months=1)).isoformat())
print((dt.date.fromisoformat('2024-12-31') + M.relativedelta(months=1)).isoformat())
print((D.fromisoformat('1900-01-31') + RM.relativedelta(months=1)).isoformat())
print((D.fromisoformat('2000-01-31') + relativedelta(months=1)).isoformat())
print(D.fromisoformat('2024-02-29').isoformat())
print(False and bool((D.fromisoformat('0000-01-01') + R(months=1)).isoformat()), True or bool((D.fromisoformat('9999-12-31') + R(months=1)).isoformat()))
if False:
    print((D.fromisoformat('2024-13-01') + R(months=1)).isoformat())
''']
bad=[decl+f'print({expr("2024-01-31", v)})\n' for v in ('R()','R(months=2)','R(months=True)','R(months=1.0)','R(months=-1)','R(months=+1)','R(months=1+0)','R(months=1,days=1)','R(month=1)','R(1)','R(**{"months":1})','R(*[1],months=1)','R(open("MUST_NOT_EXIST","w"))')]
bad += [decl+x+'\n' for x in (
 'R(months=1)','a=R(months=1)','print(D.fromisoformat("2024-01-01")+R(months=1))',
 'print((R(months=1)+D.fromisoformat("2024-01-01")).isoformat())',
 'print((D.fromisoformat("2024-01-01")-R(months=1)).isoformat())',
 'print((D(2024,1,1)+R(months=1)).isoformat())',
 'print((D.fromisoformat("2024-01-01")+R(months=1)).year)',
 'print((D.fromisoformat("2024-01-01")+R(months=1)).isoformat(1))',
 'print((D.fromisoformat("2024-01-01")+R(months=1)).isoformat(sep="/"))',
 'print((D.fromisoformat("2024-01-01")+R(months=1)).strftime("%F"))',
 'print((D.fromisoformat("20240101")+R(months=1)).isoformat())',
 'print((D.fromisoformat("2024-01-01"+"")+R(months=1)).isoformat())',
 's="2024-01-01"; print((D.fromisoformat(s)+R(months=1)).isoformat())',
 'm=1; print((D.fromisoformat("2024-01-01")+R(months=m)).isoformat())',
 'R=3', 'def f(R: int) -> str:\n    return (D.fromisoformat("2024-01-01")+R(months=1)).isoformat()',
 'from dateutil.relativedelta import *','from dateutil import parser','from dateutil.relativedelta import relativedelta as print',
 'import dateutil','import dateutil.relativedelta as __builtins__')]
failures=[(value,error) for value,error in (
 ('0000-01-01','year 0 is out of range'),('2024-00-01','month must be in 1..12'),('2024-13-01','month must be in 1..12'),
 ('1900-02-29','day is out of range for month'),('2024-02-30','day is out of range for month'),('2024-04-31','day is out of range for month'),
 ('2024-01-00','day is out of range for month'),('9999-12-01','year 10000 is out of range'),('9999-12-31','year 10000 is out of range'))]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='dateutil-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import dateutil.relativedelta,importlib.metadata as m;assert m.version("python-dateutil")=="4.0.0"'],root))
    def paths(n,source):
        d=root/str(n);d.mkdir();p=d/'fixture.py';p.write_text(source);return d,p
    def compile_modes(n,source):
        d,p=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,p,'-o',rs],d));return d,p,rs
    for i,source in enumerate(fixtures):
        d,p,rs=compile_modes(i,source);want=ok(run([sys.executable,p],d));assert not want.stderr;p.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=ok(run([exe],d,native))
            assert (got.stdout,got.stderr)==(want.stdout,want.stderr),(i,mode,got.stdout,want.stdout,got.stderr)
            counts['runs']+=1;counts['stdout']+=len(got.stdout)
    for i,source in enumerate(bad):
        d,p=paths('bad'+str(i),source);out=d/'code.rs';old=b'// prior output\n';out.write_bytes(old)
        rej=run([sys.executable,converter,p,'-o',out],d)
        assert rej.returncode and not rej.stdout and b': error: ' in rej.stderr and out.read_bytes()==old and not (d/'MUST_NOT_EXIST').exists(),(source,rej.stderr,rej.stdout)
        counts['atomic']+=1
    for i,(value,message) in enumerate(failures):
        d,p,rs=compile_modes('err'+str(i),decl+f'print({expr(value)})\n');want=run([sys.executable,p],d);token=('ValueError: '+message).encode()
        assert want.returncode and token in want.stderr and not want.stdout;p.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native)
            assert got.returncode and token in got.stderr and b'fixture.py:3:' in got.stderr and not got.stdout,got.stderr
            counts['runtime']+=1
    for i,source in enumerate(('import dateutil.relativedelta\nprint(7)\n',decl+'print(7)\n','print(7)\n',decl+'print(D.fromisoformat("2024-02-29").isoformat())\n')):
        d,p=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,p],d));assert b'mod py_dateutil {' not in got.stdout
        counts['unused']+=1
print(f"{counts['runs']} native runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks; {len(values)} calendar cases")
