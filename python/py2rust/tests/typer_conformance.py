"""Pinned official Typer reference; no dependency installed into the compiler.

Supply the listed wheels in --reference-dir. The CPython oracle runs only
synthetic fixtures; generated Rust programs execute separately without Python.
"""
import argparse
import hashlib
import json
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile
import zipfile

WHEELS = {
    'typer-0.29.5-py3-none-any.whl': '4faa8363dddaf3637e17aa3c172ae6d8e036da07cf8956d405e9acaff78d737b',
    'pydantic-2.13.4-py3-none-any.whl': '45a282cde31d808236fd7ea9d919b128653c8b38b393d1c4ab335c62924d9aba',
    'pydantic_core-2.46.4-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl': '926c9541b14b12b1681dca8a0b75feb510b06c6341b70a8e500c2fdcff837cce',
    'annotated_doc-0.0.5-py3-none-any.whl': '117bac03a25ede5df5440e855b32d556049ca169ead221505badf432fed4b101',
    'shellingham-1.5.4-py2.py3-none-any.whl': '7ecfff8f2fd72616f7481040475a65b2bf8af90a56c89140852d1120324e8686',
    'annotated_types-0.8.0-py3-none-any.whl': 'f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0',
    'typing_extensions-4.16.0-py3-none-any.whl': '481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8',
    'typing_inspection-0.4.3-py3-none-any.whl': '5f42b23858a91e0b4ef521f5418f03a0da3c9216fd2995ef5e73463100e676cd',
    'rich-15.0.0-py3-none-any.whl': '33bd4ef74232fb73fe9279a257718407f169c09b78a87ad3d296f548e27de0bb',
    'markdown_it_py-4.0.0-py3-none-any.whl': '87327c59b172c5011896038353a81343b6754500a08cd7a4973bb48c6d578147',
    'pygments-2.19.2-py3-none-any.whl': '86540386c03d588bb81d44bc3928634ff26449851e99741617ecb9037ee5ec0b',
    'mdurl-0.1.2-py3-none-any.whl': '84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8',
    'click-8.5.1-py3-none-any.whl': '8bb5376d2006950386f8c6427613334a2acadc5f559cb80e638d00b4df957e37',
}

BASE = '''import typer
app = typer.Typer()
@app.command()
def greet(name: str) -> None:
    print(name)
    print(len(name))
app()
'''
ALIASED = BASE.replace('import typer','import typer as ty').replace('typer.Typer()', 'ty.Typer(add_completion=False)').replace(' -> None','').replace('\napp()\n','\nif __name__ == "__main__":\n    app()\n')
COMPOSED = '''from typer import Typer as CLI
from click import echo
from io import StringIO
from rich.text import Text
main_app = CLI(add_completion=False)
@main_app.command()
def greet(text: str) -> None:
    stream = StringIO()
    echo(Text(text).plain, file=stream, nl=True)
    print(stream.getvalue())
main_app()
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference-dir', required=True, type=pathlib.Path)
    p.add_argument('--converter', type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py')
    p.add_argument('--rustc', default='rustc')
    args = p.parse_args()
    assert sys.version_info[:2] == (3,12) and sys.platform == 'linux', 'oracle requires Linux CPython 3.12'
    rustc = pathlib.Path(shutil.which(args.rustc)).resolve()
    converter = args.converter.resolve()
    with tempfile.TemporaryDirectory(prefix='aor-typer-') as tmp:
        d=pathlib.Path(tmp)
        refpaths=[]
        for name,digest in WHEELS.items():
            wheel=(args.reference_dir/name).resolve()
            assert hashlib.sha256(wheel.read_bytes()).hexdigest()==digest, name
            if name.startswith('pydantic_core-'):
                # Native extension belongs only to the independently pinned oracle.
                with zipfile.ZipFile(wheel) as z:
                    assert all(not x.startswith('/') and '..' not in pathlib.PurePosixPath(x).parts for x in z.namelist())
                    core=d/'reference-only';z.extractall(core);refpaths.append(core)
            else: refpaths.append(wheel)
        refs={'PATH':'/nonexistent','LC_ALL':'C.UTF-8','TERM':'dumb','NO_COLOR':'1','PYTHONUTF8':'1','PYTHONPATH':os.pathsep.join(map(str,refpaths))}
        native={'PATH':'/nonexistent','LC_ALL':'C.UTF-8','TERM':'dumb','NO_COLOR':'1'}
        def run(cmd,env=native):
            return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
        count=stdout=bad=0
        vectors=[['Bob'],[''],['a b'],['-'],['--','-foo'],['--','--'],['--',''],['Привет 😀'],['a\x07\t\n\x1b[31mX\x1b[0m'],['a'*4096],['界'*1365+'x']]
        for i,source in enumerate((BASE,ALIASED,COMPOSED)):
            path=d/f'case-{i}.py';path.write_text(source,encoding='utf-8');rs=d/'native.rs'
            conv=run([sys.executable,converter,path,'-o',rs]);assert conv.returncode==0,conv.stderr
            binaries=[]
            for mode in ('debug','opt'):
                exe=d/mode;c=run([rustc,'--edition=2021',*([] if mode=='debug' else ['-O']),rs,'-o',exe],{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr;binaries.append(exe)
            for av in vectors:
                oracle=run([sys.executable,'-S',path,*av],refs);assert oracle.returncode==0,oracle.stderr
                for exe in binaries:
                    actual=run([exe,path,*av]);assert (actual.returncode,actual.stdout,actual.stderr)==(oracle.returncode,oracle.stdout,oracle.stderr),(source,av[:1],actual.stderr,oracle.stderr)
                    count+=1;stdout+=len(actual.stdout)
            # Out of supported runtime domain: exact diagnostic, no callback.
            for av in ([],['two','vals'],['--help'],['-x'],['--'],['a'*4097],['--','x','y']):
                for exe in binaries:
                    actual=run([exe,path,*av]);assert actual.returncode!=0 and actual.stdout==b'' and b'Typer subset requires one positional str' in actual.stderr,actual.stderr;bad+=1
            for exe in binaries:
                actual=run([exe,path,'Bob'],{**native,f'_CASE_{i}.PY_COMPLETE':'complete_bash'});assert actual.returncode!=0 and actual.stdout==b'' and b'does not support shell completion' in actual.stderr;bad+=1
        # A larger parser matrix uses the actual Typer CliRunner reference with
        # explicit argv vectors and the same one positional str callback. No
        # completion/installation flags are invoked; add_completion=False.
        rng=random.Random(122)
        vals=['','-','--','--help','-v','--unknown','a b','é','😀','\t','\n','\x1b[31m','x'*4096,'x'*4097]
        vals += [''.join(rng.choice('abc -_é界😀\t\n') for _ in range(rng.randrange(1,51))) for _ in range(160)]
        matrix=[[]]
        for val in vals:
            matrix += [[val],['--',val],['a',val]]
        # Avoid executing a valid help command in the direct matrix (the new
        # subset intentionally omits help). Unknown options only use fixed text.
        matrix=[x for x in matrix if '--help' not in x[:1] and not (len(x)==2 and x[0]=='a' and x[1]=='--help')]
        path=d/'oracle_matrix.py';path.write_text('''import json,sys,typer\nfrom typer.testing import CliRunner\napp=typer.Typer(add_completion=False)\nseen=[]\n@app.command()\ndef greet(text:str)->None:\n    seen.append(text)\nr=CliRunner()\nout=[]\nfor args in json.load(open(sys.argv[1])):\n    seen.clear()\n    result=r.invoke(app,args)\n    out.append([result.exit_code, list(seen)])\nprint(json.dumps(out,ensure_ascii=True))\n''')
        matrix_path=d/'matrix.json';matrix_path.write_text(json.dumps(matrix))
        oracle=run([sys.executable,'-S',path,matrix_path],refs);assert oracle.returncode==0,oracle.stderr
        results=json.loads(oracle.stdout);assert len(results)==len(matrix)
        path=d/'case-0.py';rs=d/'matrix.rs';conv=run([sys.executable,converter,path,'-o',rs]);assert conv.returncode==0,conv.stderr
        for mode in ('debug','opt'):
            exe=d/('matrix-'+mode);c=run([rustc,'--edition=2021',*([] if mode=='debug' else ['-O']),rs,'-o',exe],{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr
            for av,(code,seen) in zip(matrix,results):
                # Native cap is part of the documented subset, not a Typer limit.
                accepted=code==0 and len(seen)==1 and len(seen[0].encode())<=4096
                # Typer accepts redundant terminal -- after a positional; not in our shape.
                accepted=accepted and (len(av)==1 or (len(av)==2 and av[0]=='--'))
                actual=run([exe,path,*av]);
                if accepted:
                    v=seen[0];assert actual.returncode==0 and actual.stdout==(v+'\n'+str(len(v))+'\n').encode() and actual.stderr==b'',(av,actual.stderr)
                else: assert actual.returncode!=0 and not actual.stdout,(av,actual.stdout,actual.stderr)
                count+=1;stdout+=len(actual.stdout)
        unsupported=[
            BASE.replace('typer.Typer()','typer.Typer(1)'),BASE.replace('typer.Typer()','typer.Typer(add_completion=True)'),
            BASE.replace('typer.Typer()','typer.Typer(help="q")'),BASE.replace('app =','app = alias ='),
            BASE.replace('@app.command()','@app.command'),BASE.replace('@app.command()','@app.command("one")'),
            BASE.replace('@app.command()','@app.command()\n@other'),BASE.replace('@app.command()','@other.command()'),
            BASE.replace('name: str','name: int'),BASE.replace('name: str','name'),BASE.replace('name: str','name: str="a"'),
            BASE.replace('name: str','name: str,other: str'),BASE.replace('name: str','*,name: str'),
            BASE.replace('name: str','name: str,/'),BASE.replace('name: str','*name: str'),BASE.replace('-> None','-> int'),
            BASE.replace('def greet','async def greet'),BASE.replace('app()\n','app("x")\n'),
            BASE.replace('app()\n','app(standalone_mode=False)\n'),BASE+'app()\n',BASE.replace('app()\n','print(1)\napp()\n'),
            BASE.replace('print(name)','print(app)'),BASE.replace('print(name)','app.command()'),
            BASE.replace('app()\n','result=app()\n'),BASE.replace('app()\n','if True:\n    app()\n'),
            BASE.replace('app()\n','if __name__=="__main__":\n    app()\nelse:\n    app()\n'),
            BASE.replace('import typer','from typer import Typer as str\nimport typer'),
            BASE.replace('app =','print ='),BASE.replace('def greet','def len'),BASE.replace('name: str','app: str'),
            'import typer\nprint(typer.Typer())\n','from typer import run\nprint(1)\n',
            'import typer\napp=typer.Typer()\nopen("MUST_NOT_EXIST","w")\n',
        ]
        for n,source in enumerate(unsupported):
            path=d/'bad.py';path.write_text(source);rs=d/'protected.rs';prior=b'// unchanged';
            for form in ('stdout','new','existing'):
                rs.unlink(missing_ok=True)
                if form=='existing':rs.write_bytes(prior)
                conv=run([sys.executable,converter,path,*(() if form=='stdout' else ('-o',rs))]);assert conv.returncode!=0 and not conv.stdout and b'bad.py:' in conv.stderr,(n,form,conv.stdout,conv.stderr)
                if form=='existing':assert rs.read_bytes()==prior
                else:assert not rs.exists()
                assert not (d/'MUST_NOT_EXIST').exists()
                bad+=1
        path=d/'lazy.py';path.write_text('print(1)\n');a=run([sys.executable,converter,path]);path.write_text('import typer\nprint(1)\n');b=run([sys.executable,converter,path]);assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_typer' not in b.stdout
        print(f'PASS {count} native debug/opt runs; {stdout} stdout bytes; {bad} explicit rejects; {len(matrix)} parser vectors; unused import unchanged')

if __name__=='__main__':main()
