"""Offline conformance against hash-pinned pure reference wheels, not installed."""
import argparse, datetime, hashlib, os, pathlib, shutil, subprocess, sys, tempfile, zipfile

PINS = {
    'holidays-0.111-py3-none-any.whl': '5c3efd8f343c786df333e65b38d98661d584207349ebaaa75426131067ebb504',
    'python_dateutil-2.9.0.post0-py2.py3-none-any.whl': 'a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427',
    'six-1.17.0-py2.py3-none-any.whl': '4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274',
}
PREFIX = 'from holidays import country_holidays as H\n'
Q = "H('US', years=[2024])"
REJECTS = (
    "print(H)", f"print({Q})", f"calendar={Q}", f"print({Q}['2024-01-01'])",
    f"print({Q}.get('2024-01-01'))", f"print(bool({Q}))", f"print(str({Q}))",
    f"print('2024-01-01' in {Q} in 'x')", f"print({Q} == 1)", f"print({Q} in 'x')",
    f"print('2023-12-31' in {Q})", f"print('2025-01-01' in {Q})",
    f"print('2024-02-30' in {Q})", f"print('2024-04-31' in {Q})",
    f"print('2024-00-01' in {Q})", f"print('2024-13-01' in {Q})",
    f"print('2024-12-00' in {Q})", f"print('2024-1-01' in {Q})",
    f"print('2024-01-1' in {Q})", f"print('2024-01-01 ' in {Q})",
    f"print('２０２４-01-01' in {Q})", f"print(b'2024-01-01' in {Q})",
    f"print(20240101 in {Q})", f"x='2024-01-01'\nprint(x in {Q})",
    f"print(('2024-01-'+'01') in {Q})", "print('2024-01-01' in H('CA',years=[2024]))",
    "print('2024-01-01' in H(country='US',years=[2024]))",
    "print(len(H('US',years=(2024,))))", "print(len(H('US',years=2024)))",
    "print(len(H('US',years=[2024,2025])))", "print(len(H('US',years=[2024.0])))",
    "print(len(H('US',years=[True])))", "print(len(H('US',years=[+2024])))",
    "print(len(H('US',years=[2023])))", "print(len(H('US',years=[2024], observed=False)))",
    "print(len(H('US',years=[2024], language='en_US')))", "print(len(H('US',years=[2024], expand=False)))",
    "print(len(H('US',years=[2024], subdiv='CA')))", "print(len(H('US', years=[2024], **{})))",
    "print(len(H(*['US'],years=[2024])))", "print(len(H('US',years=[*[]])))",
    "print(len(H('US',years=[2024],years=[2024])))", "print(len(H('US',years=[2024],categories='public')))",
    "print(len(H('US',years=[open('MUST_NOT_EXIST','w')])))",
    "print(len(H(open('MUST_NOT_EXIST','w'),years=[2024])))",
    "H=3", "def f(H:int)->int:\n    return H", "import holidays as print",
    "from holidays import country_holidays as __builtins__", "from holidays import US",
    "import holidays.countries", "from holidays import *",
    "__builtins__=1\nprint(len(H('US',years=[2024])))",
    "def f()->int:\n    __builtins__=1\n    return len(H('US',years=[2024]))",
)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference-dir', type=pathlib.Path, required=True)
    p.add_argument('--converter', type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py')
    p.add_argument('--rustc', default='rustc')
    o=p.parse_args()
    assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
    refs=[(o.reference_dir/name).resolve() for name in PINS]
    for ref,expected in zip(refs,PINS.values()):
        assert hashlib.sha256(ref.read_bytes()).hexdigest()==expected
    with zipfile.ZipFile(refs[0]) as z:
        notices=[z.read('holidays-0.111.dist-info/licenses/'+name).decode().splitlines() for name in ('LICENSE','CONTRIBUTORS')]
    converter=o.converter.resolve(); rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
    native={'PATH':'','LC_ALL':'C.UTF-8'}
    ref_env={**native,'PYTHONPATH':os.pathsep.join(map(str,refs)),'PYTHONUTF8':'1'}
    def run(cmd,d,env=native):
        return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    runs=outbytes=atomic=unused=0
    with tempfile.TemporaryDirectory(prefix='aor-holidays-') as td:
        d=pathlib.Path(td); src=d/'test.py'; rs=d/'test.rs'
        def both(source):
            nonlocal runs,outbytes
            src.write_text(source)
            tr=run([sys.executable,converter,src,'-o',rs],d)
            assert tr.returncode==0,(source[:300],tr.stderr)
            code=rs.read_text()
            assert 'mod py_holidays' in code and PINS[refs[0].name] in code
            assert all(('// '+line if line else '//') in code for notice in notices for line in notice)
            ref=run([sys.executable,'-S',src],d,ref_env)
            assert ref.returncode==0 and not ref.stderr,ref.stderr
            src.unlink()
            for flags in ([],['-O']):
                exe=d/'test'
                b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')})
                assert b.returncode==0,b.stderr
                got=run([exe],d)
                assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(source[:200],got.stderr,ref.stderr)
                runs+=1;outbytes+=len(got.stdout)
        # Compare actual holiday package and compiled Rust for all 366 day pairs.
        for month in range(1,13):
            dates=[str(datetime.date(2024,1,1)+datetime.timedelta(days=i)) for i in range(366) if (datetime.date(2024,1,1)+datetime.timedelta(days=i)).month==month]
            lines=PREFIX+f'print(len({Q}))\n'
            for date in dates:
                lines+=f'print({date!r} in {Q}, {date!r} not in {Q})\n'
            both(lines)
        for imp,callee in [('import holidays\n','holidays.country_holidays'),('import holidays as M\n','M.country_holidays'),('from holidays import country_holidays\n','country_holidays'),(PREFIX,'H')]:
            c=callee+"('US', years=[2024])"
            both(imp+f"def is_holiday()->bool:\n    return '2024-12-25' in {c}\n"
                 + f"x=is_holiday()\nprint(x,len({c}), '2024-02-29' not in {c})\n"
                 + f"print(False and '2024-01-01' in {c}, True or '2024-01-01' not in {c})\n")
        for stmt in REJECTS:
            src.write_text(PREFIX+stmt+'\n');rs.write_bytes(b'old')
            for flags in ([],['-o',rs]):
                got=run([sys.executable,converter,src,*flags],d)
                assert got.returncode!=0 and not got.stdout and b'error:' in got.stderr and b'Traceback' not in got.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(stmt,got.stderr)
                atomic+=1
            rs.unlink()
            got=run([sys.executable,converter,src,'-o',rs],d)
            assert got.returncode!=0 and not got.stdout and not rs.exists(),(stmt,got.stderr)
            atomic+=1
        src.write_text('print(1)\n');plain=run([sys.executable,converter,src],d)
        for imp in ('import holidays\n','import holidays as M\n','from holidays import country_holidays\n',PREFIX):
            src.write_text(imp+'print(1)\n');got=run([sys.executable,converter,src],d)
            assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_holidays' not in got.stdout
            unused+=1
    print(f'PASS holidays: {runs} reference binary runs, {outbytes} exact stdout bytes, {atomic} atomic rejects, {unused} unused imports, all 366 days and both comparisons checked')

if __name__=='__main__': main()
