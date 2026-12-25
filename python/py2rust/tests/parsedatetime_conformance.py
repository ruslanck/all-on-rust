"""Offline conformance for parsedatetime 2.6 numeric absolute-date projections.

Use the hash-pinned official pure Python wheel strictly as a reference;
never install it or execute any supplied user program.
"""
import argparse, datetime, hashlib, os, pathlib, random, shutil, subprocess, sys, tempfile

SHA = "cb96edd7016872f58479e35879294258c71437195760746faffedb692aef000b"
PREFIX = 'import parsedatetime as P\nfrom parsedatetime import Calendar as C\nfrom datetime import datetime as D\n'
CALL = 'C().parse("2024-01-02",sourceTime=D(2020,2,29,12,34,56))'
REJECTS = [
    'x=C()', 'x='+CALL, 'print('+CALL+'[0])',
    'print('+CALL+'[2])', 'print('+CALL+'[-1])', 'print('+CALL+'[True])',
    'print('+CALL+'[0][9])', 'print('+CALL+'[0][-1])',
    'print('+CALL+'[0][True])', 'print('+CALL+'[0][0:1])',
    'print('+CALL+'[0].tm_year)', 'i=1\nprint('+CALL+'[i])',
    'i=1\nprint('+CALL+'[0][i])', 'print('+CALL+'[0][0+1])',
    'print('+CALL+'[1][0])',
    'print(C(version=1).parse("2024-01-02",sourceTime=D(2020,1,1))[1])',
    'print(C().parse("2024-01-02")[1])',
    'print(C().parse("2024-01-02",D(2020,1,1))[1])',
    'print(C().parse("2024-01-02",sourceTime=D(2020,1,1),version=1)[1])',
    'print(C().parse("2024-01-02",sourceTime=None)[1])',
    'print(C().parse("2024-01-02",sourceTime=D(2020,1,1,0,0,0,0))[1])',
    'print(C().parse("2024-01-02",sourceTime=D(2020,1,1,fold=0))[1])',
    'print(C().parse("2024-01-02",sourceTime=D(2020,1,1,tzinfo=None))[1])',
    'print(C().parse("2024-01-02",sourceTime=D(2020,1,True))[1])',
    'print(C().parse("2024-01-02",sourceTime=D(2020,1,1+0))[1])',
    'print(C().parse("2024-01-02",sourceTime=D(2147483648,1,1))[1])',
    'print(C().parse("2024-01-02",sourceTime=D(2020,1))[1])',
    'print(C().parse("2024-01-02",sourceTime=D(*[2020,1,1]))[1])',
    'print(C().parse("2024-01-02",sourceTime=D(2020,1,1,**{}))[1])',
    'print(C().parse(*["2024-01-02"],sourceTime=D(2020,1,1))[1])',
    'print(C().parse(datetimeString="2024-01-02",sourceTime=D(2020,1,1))[1])',
    'print(C().parse("2024-01-02",**{})[1])',
    'print(C().parse(1,sourceTime=D(2020,1,1))[1])',
    'print(C().parse("2024-01-02",sourceTime=open("MUST_NOT_EXIST","w"))[1])',
    'print(C().parse(open("MUST_NOT_EXIST","w"),sourceTime=D(2020,1,1))[1])',
    'print(C().parseDate("2024-01-02",sourceTime=D(2020,1,1))[1])',
    'C=1', 'import parsedatetime as print',
    'from parsedatetime import Calendar as __annotations__',
    'from parsedatetime import *', 'from parsedatetime import Constants',
]
BAD_SOURCES = [
    (0,1,1), (10000,1,1), (-2147483648,1,1), (2147483647,1,1),
    (2020,0,1), (2020,13,1), (2020,1,0), (2020,1,32), (1900,2,29),
    (2024,4,31), (2020,2,29,24), (2020,2,29,-1),
    (2020,2,29,23,60), (2020,2,29,23,-1), (2020,2,29,23,59,-1),
    (2020,2,29,23,59,60),
]
BAD_TARGETS = [
    "today", "2024/01/02", "2024-1-02", "2024-01-2", "２０２４-01-02",
    " 2024-01-02", "2024-01-02 ", "2024-01-02T00:00:00", "",
    "2024-01-02\x00", "0000-01-01", "0999-12-31", "2023-02-29",
    "2024-00-01", "2024-13-01", "2024-04-31", "2024-12-00",
]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference',type=pathlib.Path,required=True)
    p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py')
    p.add_argument('--rustc',default='rustc')
    o=p.parse_args()
    assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
    ref=o.reference.resolve()
    assert hashlib.sha256(ref.read_bytes()).hexdigest()==SHA
    converter=o.converter.resolve();rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
    native={'PATH':'','LC_ALL':'C.UTF-8','TZ':'UTC'}
    python_env={**native,'PYTHONPATH':str(ref),'PYTHONUTF8':'1'}
    def run(cmd,d,env=native):
        return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,
                              capture_output=True,timeout=90)
    valid_runs=outbytes=atomic=invalid_runs=unused=0
    with tempfile.TemporaryDirectory(prefix='aor-parsedatetime-') as td:
        d=pathlib.Path(td);path=d/'test.py';rs=d/'test.rs'
        def compare(src, expected_error=None, outside=False):
            nonlocal valid_runs,outbytes,invalid_runs
            path.write_text(src,encoding='utf-8')
            t=run([sys.executable,converter,path,'-o',rs],d)
            assert t.returncode==0,(src[:300],t.stderr)
            assert 'mod py_parsedatetime' in rs.read_text()
            oracle=None
            if not outside:
                oracle=run([sys.executable,'-S',path],d,python_env)
                if expected_error is None:
                    assert oracle.returncode==0 and not oracle.stderr,oracle.stderr
                else:
                    assert oracle.returncode!=0 and expected_error in oracle.stderr,oracle.stderr
            path.unlink()
            for mode,flags in [('debug',[]),('optimized',['-O'])]:
                exe=d/mode
                b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')})
                assert b.returncode==0,b.stderr
                got=run([exe],d)
                if expected_error is None:
                    assert (got.returncode,got.stdout,got.stderr)==(oracle.returncode,oracle.stdout,oracle.stderr),(src[:100],got.stderr,oracle.stderr)
                    valid_runs+=1;outbytes+=len(got.stdout)
                else:
                    assert got.returncode!=0 and not got.stdout and expected_error in got.stderr,got.stderr
                    invalid_runs+=1
        for imp,constructor,dt in (
            ('import parsedatetime\nimport datetime\n','parsedatetime.Calendar','datetime.datetime'),
            ('import parsedatetime as PD\nimport datetime as DT\n','PD.Calendar','DT.datetime'),
            ('from parsedatetime import Calendar\nfrom datetime import datetime\n','Calendar','datetime'),
            (PREFIX,'C','D'),
        ):
            q=f"{constructor}().parse(get('2024-01-02'),sourceTime={dt}(2020,2,29,12,34,56))"
            expr=f"{constructor}().parse('9999-12-31',sourceTime={dt}(1,1,1))"
            compare(imp+"def get(s: str)->str:\n    print('once')\n    return s\n"+
                    f'print({q}[1])\n'+''.join(f'print({expr}[0][{i}])\n' for i in range(9))+
                    'print(False and bool('+q+'[1]))\n')
        rng=random.Random(741852)
        pairs=[(datetime.date(1000,1,1),(1,1,1)),(datetime.date(9999,12,31),(9999,12,31,23,59,59)),
               (datetime.date(2000,2,29),(1900,2,28,12,34,56)),(datetime.date(1900,2,28),(2000,2,29))]
        for _ in range(96):
            target=datetime.date.fromordinal(rng.randint(datetime.date(1000,1,1).toordinal(),datetime.date.max.toordinal()))
            source=datetime.date.fromordinal(rng.randint(1,datetime.date.max.toordinal()))
            values=(source.year,source.month,source.day,rng.randrange(24),rng.randrange(60),rng.randrange(60))
            pairs.append((target,values[:rng.randint(3,6)]))
        src=PREFIX
        for target,values in pairs:
            call=f"C().parse({target.isoformat()!r},sourceTime=D{values!r})"
            src+='print('+','.join([call+'[1]']+[call+f'[0][{i}]' for i in range(9)])+')\n'
        compare(src)
        for fields in BAD_SOURCES:
            try:datetime.datetime(*fields)
            except ValueError as exc:token=('ValueError: '+str(exc)).encode()
            else:raise AssertionError(fields)
            compare(PREFIX+f'print(C().parse("2024-01-02",sourceTime=D{fields!r})[1])\n',token)
        for msg in BAD_TARGETS:
            compare(PREFIX+f'print(C().parse({msg!r},sourceTime=D(2020,1,1))[1])\n',
                    b'parsedatetime subset requires',outside=True)
        for src in REJECTS:
            path.write_text(PREFIX+src+'\n');rs.write_bytes(b'old')
            for flags in ([],['-o',rs]):
                tr=run([sys.executable,converter,path,*flags],d)
                assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and b'Traceback' not in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(src,tr.stderr);atomic+=1
            rs.unlink()
            tr=run([sys.executable,converter,path,'-o',rs],d)
            assert tr.returncode!=0 and not tr.stdout and not rs.exists();atomic+=1
        path.write_text('print(1)\n');plain=run([sys.executable,converter,path],d)
        for imp in ('import parsedatetime\n','from parsedatetime import Calendar\n',PREFIX):
            path.write_text(imp+'print(1)\n');got=run([sys.executable,converter,path],d)
            assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_parsedatetime' not in got.stdout;unused+=1
    print(f'PASS parsedatetime: {valid_runs} reference binary runs, {outbytes} exact stdout bytes, {invalid_runs} runtime diagnostics, {atomic} atomic rejects, {unused} unused imports')
if __name__=='__main__':main()
