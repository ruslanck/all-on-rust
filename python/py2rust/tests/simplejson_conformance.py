"""Pinned simplejson 4.3.0 restricted JSON vs actual compiled Rust."""
from __future__ import annotations
import argparse,hashlib,itertools,json,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN="48d5d79d723300b49f18bbd88d786c0410cc58b869c121024a132e2e49f9cf35"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import simplejson as s\nfrom simplejson import dumps as d, loads as l\n"
def vectors():
    vals=[None,True,False,0,-1,-(1<<127),(1<<127)-1,'','"\\/\x00\x7f\b\t\f\r\n', 'éЯ\u0301\u2028\u2029🦆\U0010ffff',[],[0,-1,-(1<<127),(1<<127)-1]]
    vals += [chr(i) for i in range(256)]
    r=random.Random(152)
    alphabet=[chr(i) for i in range(256)]+list('Я雪é🦆\U0010ffff\u200d\u2028\u2029\ue000\ufeff')
    for _ in range(480):
        vals.append(r.choice([r.randrange(-(1<<127),1<<127), ''.join(r.choices(alphabet,k=r.randrange(40))),[r.randrange(-(1<<127),1<<127) for _ in range(r.randrange(20))]]))
    return vals
def generate():
    data=[]
    for i,val in enumerate(vectors()):
        for ascii_flag in (True,False):
            doc=json.dumps(val,ensure_ascii=ascii_flag)
            data.append(('\r\t '+doc+' \n',val))
    data += [('-0',0),(' [ -0 , 0 ] ',[0,0]),('"\\uD83E\\uDD86"', '🦆'),('"\\/\\u002F"', '//'),
             ('"'+'é'*2047+'"','é'*2047),('"'+'a'*4094+'"','a'*4094),('['+','.join(['0']*2047)+']',[0]*2047)]
    return data
def make(batch):
    # Compare both dump on literal typed input and load round-trip. List
    # references remain independent, mutable aliases and new loads tested separately.
    lines=[HEADER]
    for i,(doc,val) in enumerate(batch):
        # Large vector only passed via loads to avoid unnecessary huge source list.
        lines += [f"print(d(l({doc!r})))",f"print(s.dumps(s.loads({doc!r}), ensure_ascii=False))"]
        if len(repr(val))<1800:
            lines += [f"print(d({val!r}), d({val!r}, ensure_ascii=False))"]
    return '\n'.join(lines)+'\n'
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference',type=Path,required=True)
    parser.add_argument('--rustc',default='rustc')
    parser.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=parser.parse_args();wheel=args.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN and sys.version_info[:3]==(3,12,16)
    rustc=shutil.which(args.rustc);assert rustc
    refenv={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    refenv.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",PYTHONPATH=str(wheel))
    env={k:v for k,v in refenv.items() if k!='PYTHONPATH'}
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-2000:])
    data=generate();total=runs=rejects=0
    with tempfile.TemporaryDirectory(prefix='aor-simplejson-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        probe=run([sys.executable,'-S','-c',"import simplejson,sys; print(simplejson.__version__); assert sys.argv[1] in simplejson.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'4.3.0\n'
        for i in range(0,len(data),48):
            src.write_text(make(data[i:i+48]))
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,args.converter.resolve(),src,'-o',rust],folder);require(tr)
            assert b'mod py_simplejson' in rust.read_bytes() and b'mod py_json' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout)
        src.write_text(HEADER+'''
import heapq as h
def effect(t: str) -> str:
    print("once")
    return t
def emit() -> None:
    print("once none")
x=l('[-2,1,3]')
y=x
z=l('[1,-2,3]')
print(d(x),d(y),d(z))
h.heappush(y,4)
print(d(x),d(y),d(z))
print(d(effect("Я🦆")), d(emit()))
print(False and bool(d(emit())), True or bool(d(emit())))
''')
        want=run([sys.executable,'-S',src],folder,refenv);require(want)
        tr=run([sys.executable,args.converter.resolve(),src,'-o',rust],folder);require(tr);src.unlink()
        for flags in ([],['-O']):
            built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
            got=run([exe],folder,env|{'PATH':''});require(got);assert got.stdout==want.stdout and not got.stderr
            runs+=1;total+=len(got.stdout)
        outside = ['', 'NaN','Infinity','1.5','1e9','true false','+1','01','-01','{}','[true]','[null]','[[]]','[1,]','1e400','"\\uD800"','"\\uDC00"', '"\\uD800\\uD000"','"\\u00gg"','"\\x00"','"\x00"','\ufeff1','\xa01','"'+('é'*2048)+'"','"'+('a'*4095)+'"','['*1800+'0'+']'*1800,'170141183460469231731687303715884105728','[-170141183460469231731687303715884105729]']
        operations=[f"l({x!r})" for x in outside]+[
            "l()","l('1',2)","l(s='1')","l('1', parse_float=float)","l(*['1'])","l(b'1')","l('1'+'2')","x='1'\nl(x)",
            "d(1.0)","d({'x':1})","d([True])","d((1,))","d([1,[2]])","d(1,ensure_ascii=0)","d(1,indent=None)",
            "d(1,2)","d(obj=2)","d(1,ensure_ascii=not True)","s.load('MUST_NOT_EXIST')","from simplejson import *","from simplejson import load","import simplejson as str","from simplejson import dumps as __builtins__","s=1","l(open('MUST_NOT_EXIST','w'))",
        ]
        for stmt in operations:
            src.write_text(HEADER+stmt+'\n')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,args.converter.resolve(),src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED',(stmt, arg, rejected.stdout, rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                rejects+=1
        src.write_text('print(1)\n');a=run([sys.executable,args.converter.resolve(),src],folder);require(a)
        for header in ('import simplejson\n','import simplejson as T\n','from simplejson import loads\n','from simplejson import dumps as D\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,args.converter.resolve(),src],folder);require(b);assert a.stdout==b.stdout
    print(f'PASS simplejson: {len(data)} reference documents, {runs} actual binaries, {total} exact stdout bytes, {rejects} atomic rejects, 4 inert imports')
if __name__=='__main__':main()
