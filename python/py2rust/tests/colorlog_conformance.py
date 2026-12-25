"""Pinned colorlog 6.12.0 reference-only comparison with actual Rust binaries."""
import argparse
import hashlib
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile

WHEEL_SHA = '30d392604e9110045a2c2aeefc27d7a017abbab63f3a8aee594eac0801df784e'
PATTERNS = ('%(log_color)s%(levelname)s:%(name)s:%(message)s',
            '%(log_color)s%(levelname)s: %(message)s',
            '%(log_color)s%(levelname)s:%(message)s',
            '%(log_color)s%(message)s')
PREFIX = '''import logging as L
import colorlog as C
from colorlog import ColoredFormatter as F
from logging import LogRecord as R, INFO as I
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference', type=pathlib.Path, required=True)
    p.add_argument('--converter', type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py')
    p.add_argument('--rustc', default='rustc')
    opt = p.parse_args()
    assert sys.version_info[:3] == (3,12,16) and sys.platform == 'linux'
    wheel = opt.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == WHEEL_SHA and wheel.name == 'colorlog-6.12.0-py3-none-any.whl'
    rustc = pathlib.Path(shutil.which(opt.rustc)).resolve()
    conv = opt.converter.resolve()
    def run(argv,cwd,env):
        return subprocess.run(list(map(str,argv)),cwd=cwd,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
    native = {'PATH':'','LC_ALL':'C.UTF-8','TERM':'dumb'}
    source = PREFIX + '''def seen(message: str) -> str:
    print('once')
    return message
print(I, L.INFO)
print(F().format(R('srv', I, 'main.py', 0, seen('one'), (), None)))
print(C.ColoredFormatter(force_color=False).format(L.LogRecord('a', L.INFO, '', 2147483647, '', (), None)))
print(F(force_color=True, fmt='%(log_color)s%(message)s').format(R('srv', 20, '', 0, 'x\\x1b[0m', (), None)))
print(False and bool(F().format(R('srv', I, '', 0, OVER, (), None))))
'''
    source=source.replace('OVER',repr('x'*65537))
    values = ['', '\x00', '\x1b', '\x1b[0m', 'x\x1b[0m', '\x1b[0mx', 'Привет 😀', '\n\r\t\x07\x08\x0b\x0c\x7f', '%s %(key)s', 'a'*65536, 'Ж'*32768, '😀'*16384]
    for i, pattern in enumerate(PATTERNS):
        for explicit in (False,True):
            fmt = pattern + ('%(reset)s' if explicit else '')
            for k,value in enumerate(values):
                flag = ('',', force_color=False',', force_color=True')[(i+k)%3]
                source += f'print(F({fmt!r}{flag}).format(R("srv-{i}", I, "fixture.py", {k}, {value!r}, (), None)))\n'
    rng = random.Random(123)
    alphabet = ['a','\x00','\n','\r','\x1b[0m','\x1b[31m','😀','Ж','\u0301','%s','\u007f','\u0080','\U0010ffff']
    for i in range(600):
        fmt=rng.choice(PATTERNS)+rng.choice(('', '%(reset)s'))
        value=''.join(rng.choice(alphabet) for _ in range(rng.randrange(80)))
        source += f'print(F(fmt={fmt!r},force_color={rng.choice((False,True))!r}).format(R("r", 20, "", 1, {value!r}, (), None)))\n'
    runs=stdout=atomic=runtime=unused=0
    with tempfile.TemporaryDirectory(prefix='aor-colorlog-') as tmp:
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
                ref=run([sys.executable,'-S',path],d,{**env,'PYTHONPATH':str(wheel),'PYTHONUTF8':'1'});assert ref.returncode==0,ref.stderr
                for exe in binaries:
                    got=run([exe],d,env);assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(no,force,got.stderr,ref.stderr);runs+=1;stdout+=len(got.stdout)
        pattern=PATTERNS[0];rec='R("svc", I, "", 0, "x", (), None)';good='F().format('+rec+')'
        bad=[
            'F()', 'stored=F()', 'stored=R("svc",I,"",0,"x",(),None)', 'print(F)', 'print(R)',
            'F().format()', 'F().format(1)', 'F().format(record='+rec+')', 'F().format('+rec+', '+rec+')',
            'F().formatMessage('+rec+')', 'F().format(R("svc", 10, "", 0, "x", (), None))',
            'F().format(R("svc", 20.0, "", 0, "x", (), None))', 'F().format(R("svc", True, "", 0, "x", (), None))',
            'F().format(R("", I, "", 0, "x", (), None))', 'F().format(R("a.b", I, "", 0, "x", (), None))',
            'F().format(R("я", I, "", 0, "x", (), None))', 'F().format(R("svc", I, "\u00e9", 0, "x", (), None))',
            'F().format(R("svc", I, "a\\n", 0, "x", (), None))', 'F().format(R("svc", I, "", -1, "x", (), None))',
            'F().format(R("svc", I, "", True, "x", (), None))', 'F().format(R("svc", I, "", 2147483648, "x", (), None))',
            'F().format(R("svc", I, "", 0, 7, (), None))', 'F().format(R("svc", I, "", 0, "x", (1,), None))',
            'F().format(R("svc", I, "", 0, "x", [], None))', 'F().format(R("svc", I, "", 0, "x", (), True))',
            'F().format(R("svc", I, "", 0, "x", (), None, None))', 'F().format(R(name="svc",level=I,pathname="",lineno=0,msg="x",args=(),exc_info=None))',
            'F().format(R("svc", I, "", 0, open("MUST_NOT_EXIST","w"), (), None))',
            'F("%(message)s").format('+rec+')', 'F("%(log_color)s%(asctime)s").format('+rec+')',
            'F("%(log_color)s%(message)s%(reset)s%(reset)s").format('+rec+')', 'F(None).format('+rec+')',
            'F("'+pattern+'", "date").format('+rec+')', 'F(fmt="'+pattern+'", force_color=1).format('+rec+')',
            'F(force_color=None).format('+rec+')', 'flag=True; F(force_color=flag).format('+rec+')',
            'F(no_color=True).format('+rec+')', 'F(reset=False).format('+rec+')', 'F(log_colors={}).format('+rec+')',
            'F(stream=None).format('+rec+')', 'F(style="{").format('+rec+')', 'F(**{}).format('+rec+')',
            'F("'+pattern+'",fmt="'+pattern+'").format('+rec+')', 'fmt="'+pattern+'"; F(fmt).format('+rec+')',
            'from colorlog import LevelFormatter', 'from colorlog import *','from colorlog import ColoredFormatter as print',
            'import colorlog as __annotations__', good+'=1',
        ]
        for text in bad:
            path.write_text(PREFIX+text+'\n');rs.write_bytes(b'old')
            for flags in ([],['-o',rs]):
                result=run([sys.executable,conv,path,*flags],d,native)
                assert result.returncode!=0 and result.stdout==b'' and b'error:' in result.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(text,result.stderr);atomic+=1
        for value in ('a'*65537,'Ж'*32769,'😀'*16385):
            path.write_text(PREFIX+f'print(F().format(R("srv", I, "", 0, {value!r}, (), None)))\n')
            t=run([sys.executable,conv,path,'-o',rs],d,native);assert t.returncode==0,t.stderr
            for exe,flags in zip(binaries,([],['-O'])):
                c=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr
                got=run([exe],d,native);assert got.returncode!=0 and not got.stdout and b'ValueError: outside supported colorlog 65536-byte message subset' in got.stderr,got.stderr;runtime+=1
        path.write_text('print(1)\n');plain=run([sys.executable,conv,path],d,native)
        for imports in ('import colorlog\n','from colorlog import ColoredFormatter as F\n','from logging import LogRecord as R, INFO\n'):
            path.write_text(imports+'print(1)\n');got=run([sys.executable,conv,path],d,native)
            assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_colorlog' not in got.stdout;unused+=1
    print(dict(runs=runs,stdout=stdout,atomic=atomic,runtime=runtime,unused=unused),'12 boundary texts across eight formats and 600 random, exact Rust debug/opt in nine environment combinations')

if __name__ == '__main__':
    main()
