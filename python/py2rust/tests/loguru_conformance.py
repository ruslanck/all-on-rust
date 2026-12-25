"""Pinned Loguru 0.8.0 reference-only comparison with actual Rust executables."""
import argparse
import hashlib
import os
import pathlib
import random
import shutil
import subprocess as sub
import sys
import tempfile

WHEEL_SHA = 'e0fba09d6f76ba2d2f4bd1757122942f5a670c702e988b5efaeab99dacba0069'
LAYOUTS = {'{message}': '', '{level}:{message}': 'INFO:', '{level}: {message}': 'INFO: ',
           '{level} | {message}': 'INFO | ', '{level} - {message}': 'INFO - '}
PREFIX = '''from loguru import logger as L
import loguru as G
from io import StringIO as S
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference', type=pathlib.Path, required=True)
    p.add_argument('--converter', type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py')
    p.add_argument('--rustc', default='rustc')
    opt = p.parse_args()
    assert sys.version_info[:3] == (3,12,16) and sys.platform == 'linux'
    wheel = opt.reference.resolve()
    assert wheel.name == 'loguru-0.8.0-py3-none-any.whl' and hashlib.sha256(wheel.read_bytes()).hexdigest() == WHEEL_SHA
    rustc = pathlib.Path(shutil.which(opt.rustc)).resolve()
    conv = opt.converter.resolve()
    native = {'PATH':'','LC_ALL':'C.UTF-8','TERM':'dumb'}
    refenv = {**native,'PYTHONPATH':str(wheel),'PYTHONUTF8':'1'}
    def run(argv,cwd,env):
        return sub.run(list(map(str,argv)),cwd=cwd,env=env,stdin=sub.DEVNULL,capture_output=True,timeout=180)
    source=PREFIX+'''def seen(text: str) -> str:
    print("seen")
    return text
s=S()
a=s
L.remove()
G.logger.add(s, format="{level}: {message}", level='INFO', colorize=False, catch=False)
L.info("raw {braces} {}")
G.logger.info("<b>{}</b>", seen("x{y}"))
old=a.getvalue()
L.remove()
L.info("ignored")
L.add(a, format="{message}")
L.info("Привет 😀")
print(old, s.getvalue(), bool(a))
'''
    values=['','\x00','\n\r\t\x07\x08\x0b\x0c\x7f','\x1b[31mred\x1b[0m','<red>x</red>','{x} {{}} {}','Привет 😀','e\u0301','\u0080','\U0010ffff']
    for i, (fmt,prefix) in enumerate(LAYOUTS.items()):
        for k,value in enumerate(values+['a'*(65535-len(prefix)), 'Ж'*((65535-len(prefix))//2)]):
            flags=(', colorize=False', ', level="INFO"', ', catch=False', '')[(k+i)%4]
            source += f'L.remove()\ns=S()\nL.add(s, format={fmt!r}{flags})\nL.info({value!r})\nprint(s.getvalue())\n'
    rng=random.Random(124)
    alphabet=['a','\x00','\n','\r','\x1b[0m','\x1b[31m','😀','Ж','\u0301','{}','{a}','\u007f','\u0080','\U0010ffff']
    for i in range(120):
        fmt=rng.choice(tuple(LAYOUTS));v=''.join(rng.choice(alphabet) for _ in range(rng.randrange(80)))
        source += f'L.remove()\ns=S()\nL.add(s, colorize=False, format={fmt!r})\n'
        if i%2: source+=f'L.info("prefix: {{}} :suffix", {v!r})\n'
        else: source+=f'L.info({v!r})\n'
        source+='print(s.getvalue())\n'
    runs=stdout=atomic=runtime=unused=0
    with tempfile.TemporaryDirectory(prefix='aor-loguru-') as tmp:
        d=pathlib.Path(tmp);path=d/'test.py';rs=d/'test.rs';path.write_text(source)
        tr=run([sys.executable,conv,path,'-o',rs],d,native);assert tr.returncode==0,tr.stderr
        binaries=[]
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;c=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr;binaries.append(exe)
        for no in (None,'','0'):
            for force in (None,'','0'):
                env=dict(native)
                if no is not None:env['NO_COLOR']=no
                if force is not None:env['FORCE_COLOR']=force
                ref=run([sys.executable,'-S',path],d,{**refenv,**env});assert ref.returncode==0,ref.stderr
                for exe in binaries:
                    got=run([exe],d,env);assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(no,force,got.stderr,ref.stderr);runs+=1;stdout+=len(got.stdout)
        bad=[
            'print(L)', 'saved=L', 'saved=G.logger', 'L()', 'L.remove(0)', 'L.remove(handler_id=None)',
            'L.add(S())', 'L.add(S(), format="{time}")', 'L.add("MUST_NOT_EXIST", format="{message}")',
            'L.add(S(), format="{message}", colorize=True)', 'L.add(S(), format="{message}", colorize=0)',
            'L.add(S(), format="{message}", level="DEBUG")', 'L.add(S(), format="{message}", enqueue=True)',
            'L.add(S(), format="{message}", catch=True)', 'saved=L.add(S(), format="{message}")',
            'L.add(S(), format="{message}", **{})', 'L.add(S(),format="{message}",format="{message}")',
            'L.add(S(), format="{message}", level=20)', 'L.add(S("x"),format="{message}")',
            'L.add(S(), "{message}")', 'L.add(file=S(), format="{message}")',
            'L.info(1)', 'L.info("{}",1)', 'L.info("{name}","x")', 'L.info("{{}}","x")',
            'L.info("{} {}","x")', 'L.info("{}", "x", "y")', 'x="{}";L.info(x,"y")',
            'L.info("x",key="y")', 'L.info(*("x",))', 'L.info()', 'a=L.info("x")',
            'L.warning("x")', 'L.bind(name="x")', 'G.logger.configure()', 'L.info="x"',
            'from loguru import *','from loguru import other','from loguru import logger as print',
            'import loguru as __annotations__', 'L=2', 'def f(L: str) -> str:\n    return L',
            'L.info('+repr('a'*4097+'{}')+',"x")',
        ]
        for text in bad:
            path.write_text(PREFIX+text+'\n');rs.write_bytes(b'old')
            for flags in ([],['-o',rs]):
                result=run([sys.executable,conv,path,*flags],d,native)
                assert result.returncode!=0 and result.stdout==b'' and b'error:' in result.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(text,result.stderr);atomic+=1
        runtime_cases=[('L.info("x")','logger.remove() before add/info'),
                       ('L.add(S(),format="{message}")','logger.remove() before add/info'),
                       ('L.remove()\nL.add(S(),format="{message}")\nL.add(S(),format="{message}")','one active StringIO sink'),
                       ('L.remove()\nL.add(S(),format="{message}")\nL.info('+repr('a'*65537)+')','65536-byte message subset'),
                       ('L.remove()\nL.add(S(),format="{message}")\nL.info('+repr('a'*65536)+')','65536-byte record subset'),
                       ('L.remove()\nL.add(S(),format="{message}")\nL.info('+repr('a'*65535)+')\nL.info("")','65536-byte stream capacity'),
                       ('L.remove()\nL.add(S(),format="{message}")\nL.info("x{}",'+repr('a'*65536)+')','interpolation subset')]
        for source,token in runtime_cases:
            path.write_text(PREFIX+source+'\n');t=run([sys.executable,conv,path,'-o',rs],d,native);assert t.returncode==0,t.stderr
            for exe,flags in zip(binaries,([],['-O'])):
                c=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr
                got=run([exe],d,native);assert got.returncode!=0 and not got.stdout and token.encode() in got.stderr,got.stderr;runtime+=1
        path.write_text(PREFIX+'L.remove()\n');r=run([sys.executable,conv,path,'-o',rs],d,native);assert r.returncode==0,r.stderr
        for exe,flags in zip(binaries,([],['-O'])):
            c=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr
            for key,val in [('LOGURU_LEVEL','ERROR'),('LOGURU_AUTOINIT','0'),('LOGURU_ENQUEUE','1'),('LOGURU_COLORIZE','')]:
                got=run([exe],d,{**native,key:val});assert got.returncode!=0 and not got.stdout and b'no LOGURU_ environment overrides' in got.stderr;runtime+=1
        path.write_text('print(1)\n');plain=run([sys.executable,conv,path],d,native)
        for imports in ('import loguru\n','from loguru import logger as L\n',PREFIX):
            path.write_text(imports+'print(1)\n');got=run([sys.executable,conv,path],d,native)
            assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_loguru' not in got.stdout;unused+=1
    print(dict(runs=runs,stdout=stdout,atomic=atomic,runtime=runtime,unused=unused),'12 boundary texts across five sink formats and 120 random, exact Rust debug/opt in nine environment combinations')

if __name__ == '__main__':
    main()
