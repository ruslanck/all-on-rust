#!/usr/bin/env python3
"""Compare bounded static Python signatures with actual native Rust, CPython 3.12.16."""
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
RUSTC=os.environ.get('RUSTC','rustc')

def run(args,cwd):
    return sp.run(args,cwd=cwd,check=False,capture_output=True,timeout=120)

def success(result):
    assert result.returncode==0,(result.args,result.stderr.decode(errors='replace'))

def main():
    assert sys.version_info[:3]==(3,12,16),sys.version
    rng=random.Random(68)
    types=['int','float','complex','bool','str','bytes']
    results=types+['None']
    literals={'int':'0','float':'0.0','complex':'0j','bool':'False','str':'""','bytes':'b""','None':'None'}
    annotations={x:x.title() for x in results}
    specs=[([],0,'None'),([('x','int')],1,'int'),([('_a','bytes')],0,'bytes'),
           ([('x'*64,'str'),('_','bool')],1,'str'),
           ([(f'arg{i}',types[i%6]) for i in range(64)],64,'None')]
    for _ in range(180):
        n=rng.randrange(0,30)
        specs.append(([(f'p_{j}',rng.choice(types)) for j in range(n)],rng.randrange(n+1),rng.choice(results)))
    definitions=['import inspect as I','from inspect import signature as S']
    queries=[]
    native_lines=[]
    for i,(params,posonly,result) in enumerate(specs):
        names=[f'{name}: {kind}' for name,kind in params]
        if posonly:names.insert(posonly,'/')
        definitions.append(f'def fn{i}({", ".join(names)}) -> {result}: return {literals[result]}')
        call=f'str({"I.signature" if i%2 else "S"}(fn{i}))'
        queries.append(f'print({call})')
        entries=', '.join(f'("{name}", Annotation::{annotations[kind]})' for name,kind in params)
        native_lines.append(f'println!("{{}}",format_signature(&[{entries}],{posonly},Annotation::{annotations[result]}));')
    code='\n'.join(definitions+queries)+'\n'
    native='mod adapter { include!('+repr(str(ROOT/'native/inspect.rs')).replace("'",'"')+'); }\nuse adapter::*;\nfn main(){\n'+'\n'.join(native_lines)+'\n}\n'
    rejects=['x=S(fn0)','print(S(fn0))','str(S(fn0).parameters)','str(S(fn0, follow_wrapped=False))',
             'str(S(fn0()))','str(S(print))','str(S(obj=fn0))','str(S(*[fn0]))','str(S())']
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/'test.py'; output=path/'test.rs'; direct=path/'direct.rs'
        inp.write_text(code,encoding='utf-8');direct.write_text(native,encoding='utf-8')
        ref=run([sys.executable,'-I','-X','utf8',inp],path); success(ref)
        success(run([sys.executable,ROOT/'py2rust.py',inp,'-o',output],path))
        for mode in [[],['-O']]:
            binpath=path/'bin'
            for source in [output,direct]:
                success(run([RUSTC,'--edition=2021',*mode,source,'-o',binpath],path))
                actual=run([binpath],path)
                assert (actual.returncode,actual.stdout,actual.stderr)==(ref.returncode,ref.stdout,ref.stderr),(actual,ref)
            for statement in rejects:
                inp.write_text('from inspect import signature as S\ndef fn0() -> None: pass\n'+statement+'\n')
                sentinel=path/'sentinel.rs';sentinel.write_bytes(b'keep')
                result=run([sys.executable,ROOT/'py2rust.py',inp,'-o',sentinel],path)
                assert result.returncode and b'error:' in result.stderr and sentinel.read_bytes()==b'keep',(statement,result.stderr)
        print(f'{len(specs)} signatures, {len(ref.stdout)} exact stdout bytes, actual generated Rust and native direct parity in debug and -O, {len(rejects)} atomic rejects per mode')

if __name__=='__main__':main()
