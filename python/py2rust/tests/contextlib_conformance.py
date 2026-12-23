#!/usr/bin/env python3
"""CPython 3.12.16 nullcontext conformance on trusted synthetic fixtures."""
import pathlib
import random
import subprocess as sp
import sys
import tempfile
import textwrap

ROOT=pathlib.Path(__file__).resolve().parents[1]
RUSTC=__import__('os').environ.get('RUSTC','rustc')

def run(args,cwd):
    return sp.run(args,cwd=cwd,check=False,capture_output=True,timeout=60)

def success(result):
    assert result.returncode==0, (result.args, result.stderr.decode(errors='replace'))

def same(a,b):
    assert (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr),(a,b)

def main():
    assert sys.version_info[:3]==(3,12,16),sys.version
    src = ['import contextlib as C','from contextlib import nullcontext as N','import heapq']
    src.append(textwrap.dedent('''
        def tick(v: int) -> int:
            print("tick", v)
            return v
        def choose(v: int) -> int:
            with N(tick(v)) as q:
                return q
        data = [1,3]
        with N(data) as alias:
            heapq.heappush(alias, 2)
            with C.nullcontext(alias) as second:
                heapq.heappush(second, 4)
        print(data, alias, second)
        with N(tick(33)):
            print("discarded")
        with N(None):
            print("none")
        with N():
            print("default")
        for i in range(20):
            with N(tick(i)) as z:
                if i == 2:
                    continue
                if i == 17:
                    break
                print(z)
        print(z)
        if True:
            with C.nullcontext(13) as retained:
                print(retained)
        print(retained, choose(6))
    '''))
    rng=random.Random(67)
    values=['0','-1','170141183460469231731687303715884105727','(-170141183460469231731687303715884105727-1)','2.5','-0.0','3j','(-2.0+4j)','True','False',repr(''),repr('Привет 😀\n\x00'),repr(b''),repr(b'\x00\xff')]
    values.extend(str(rng.randrange(-(1<<126),1<<126)) for _ in range(90))
    values.extend(repr(''.join(rng.choice('aßЁ😀\x00\n') for _ in range(rng.randrange(1,26)))) for _ in range(65))
    values.extend(repr(bytes(rng.randrange(256) for _ in range(rng.randrange(1,32)))) for _ in range(65))
    for k,value in enumerate(values):
        src.extend((f'with N({value}) as v{k}:', f'    print(v{k})', f'print(v{k})'))
    with tempfile.TemporaryDirectory() as d:
        path=pathlib.Path(d); source=path/'test.py'; output=path/'test.rs'
        source.write_text('\n'.join(src)+'\n',encoding='utf-8')
        ref=run([sys.executable,'-I','-X','utf8',source],path); success(ref)
        success(run([sys.executable,ROOT/'py2rust.py',source,'-o',output],path))
        # Direct native generic identity consumes, preserves ownership and
        # shared identity; no wrapper copies resource state.
        direct=path/'native.rs'
        direct.write_text(f'mod adapter {{ include!({str(ROOT/"native/contextlib.rs")!r}); }}'.replace("'",'"')+'\n'+textwrap.dedent('''
            fn main() {
                let v=std::rc::Rc::new(std::cell::RefCell::new(vec![1,2,3]));
                let a=adapter::enter(v.clone());
                assert!(std::rc::Rc::ptr_eq(&v,&a));
                a.borrow_mut().push(4);
                assert_eq!(*v.borrow(),vec![1,2,3,4]);
                let b=String::from("Привет");
                let p=b.as_ptr();
                let c=adapter::enter(b);
                assert_eq!(p,c.as_ptr());
                assert_eq!(adapter::enter(i128::MIN),i128::MIN);
                assert_eq!(adapter::enter(i128::MAX),i128::MAX);
                assert_eq!(adapter::enter(()),());
            }
        '''))
        bad_cases=['with N(1,2): pass','with N(*[1]): pass','with N() as x: pass','with N(None) as x: pass','with N(1), N(2): pass','with N(enter_result=1): pass','x=N(1)','with N(1) as __annotations__: pass','from contextlib import closing']
        for opt in [[],['-O']]:
            binpath=path/'bin'
            success(run([RUSTC,'--edition=2021',*opt,output,'-o',binpath],path))
            same(run([binpath],path),ref)
            success(run([RUSTC,'--edition=2021',*opt,direct,'-o',binpath],path))
            success(run([binpath],path))
            for bad in bad_cases:
                source.write_text('from contextlib import nullcontext as N\n'+bad+'\n')
                output_bad=path/'unchanged.rs'; output_bad.write_bytes(b'keep')
                result=run([sys.executable,ROOT/'py2rust.py',source,'-o',output_bad],path)
                assert result.returncode and b'error:' in result.stderr and output_bad.read_bytes()==b'keep',(bad,result.stderr)
        print(f'{len(values)} values, {len(ref.stdout)} exact stdout bytes, two actual CLI/native debug and optimized identity checks, {len(bad_cases)} atomic rejects each mode')
if __name__=='__main__':main()
