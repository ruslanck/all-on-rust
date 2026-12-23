#!/usr/bin/env python3
"""Compare bounded lexical example extraction in native Rust and CPython."""
import doctest
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
RUSTC=os.environ.get("RUSTC","rustc")

def run(args,cwd,native=False):
    env=os.environ.copy()
    for k in ("PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE"):
        env.pop(k,None)
    if native:
        env["PATH"]=""
    return sp.run(args,cwd=cwd,env=env,capture_output=True,timeout=120)

def checked(r):
    assert r.returncode==0,(r.args,r.stderr.decode(errors="replace")[-2000:])

def records(text):
    return [(e.source,e.want,e.lineno,e.indent) for e in doctest.DocTestParser().get_examples(text)]

def encoded(text):
    return "".join(f"{len(s)}:{len(w)}:{n}:{i}\n{s}{w}" for s,w,n,i in records(text)).encode()

def main():
    assert sys.version_info[:3]==(3,12,16)
    rng=random.Random(76)
    vectors=[""," ","\n","ordinary prose","inline >>> no prompt","...",">>>",">>> ",
             ">>> # comment\nignored\n>>> 2\n2",">>> # c\n...\n",">>> # c\n...\n...\n",
             ">>> x\n...\n\n",">>> x\n... \n\n",">>> x\n3  ",
             "   >>> x\n   3  \n","   >>> x\n    shifted\n    extra   ",
             "  Heading\n    >>> if True:\n    ...     print(3)\n    3\n\n    >>> 4\n    4",
             ">>> x\n<BLANKLINE>\nend\n\n>>> y",">>> 1\n>>> 2\n2",
             ">>>    # comment\nnot used\n\n   >>> x\n   y",">>> a\n... b\n...\n\n",
             ">>> __import__('pathlib').Path('must-not-exist').touch()\n",
             ">>> "+("x"*65532), "\n"*4095, ">>> x\n"*256]
    for _ in range(1200):
        lines=[]
        for _ in range(rng.randrange(5)):
            n=rng.randrange(8); prefix=" "*n
            lines += [rng.choice([""," ",prefix+"heading",prefix+">>> "+rng.choice(["x","# comment"," ","'hello'", "if True:"]),prefix+">>>"])]
            if lines[-1].lstrip(" ").startswith(">>>"):
                for _ in range(rng.randrange(4)):
                    lines.append(prefix+rng.choice(["...", "... "+rng.choice(["x","# comment"," ", "    print(7)"])]))
                for _ in range(rng.randrange(4)):
                    lines.append(prefix+rng.choice(["result","   answer  ","<BLANKLINE>"]))
            lines.append(rng.choice([""," ","  "]))
        vectors.append("\n".join(lines))
    # Independently parse reference outputs only, never execute embedded examples.
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"test.py"; output=path/"test.rs"; binary=path/"binary"
        isolate=path/"isolated";isolate.mkdir()
        # Exercise native parser directly, with length framing; no Python runtime.
        rust=(ROOT/"native/doctest.rs").read_text()
        harness="mod py_doctest {\n"+rust+"\n}\nfn main(){\nlet inputs = [\n"
        for text in vectors:
            literal='"'+text.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')+'"'
            harness+=literal+",\n"
        harness+='];\nfor text in inputs { for ex in py_doctest::examples(text).unwrap() { let s=ex.source(); let w=ex.want(); print!("{}:{}:{}:{}\\n{}{}",s.len(),w.len(),ex.lineno(),ex.indent(),s,w); }}\n'
        invalid=[">>>no-space",">>> x\n ... y",">>> x\n...y","   >>> x\nless_indent",">>> x\n>>>bad",
                 ">>> x\t\n","\r\n>>> 1","é","\0",">>> x #doctest: +SKIP",
                 ">>> x\nTraceback (most recent call last):\nError","x"*65537,
                 "\n"*4096,">>> x\n"*257]
        for text in invalid:
            literal='"'+text.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n').replace('\r','\\r').replace('\t','\\t').replace('\0','\\0')+'"'
            harness+=f'assert!(py_doctest::examples({literal}).is_none());\n'
        harness+="}\n"
        output.write_text(harness)
        expected=b"".join(encoded(v) for v in vectors)
        for opt in ([],["-O"]):
            checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
            actual=run([str(binary)],isolate,True);checked(actual)
            assert actual.stdout==expected and not actual.stderr
        # Actual translator, split into small fixtures and test both build modes.
        prefix="import doctest as D\nfrom doctest import DocTestParser as P\n"
        selected=vectors[:24]+vectors[24:264]
        total=0
        for offset in range(0,len(selected),20):
            texts=selected[offset:offset+20]
            src=prefix
            for index,text in enumerate(texts):
                parser="P" if index%2 else "D.DocTestParser"
                src+=f"for e in {parser}().get_examples({text!r}):\n    print(e.source,e.want,e.lineno,e.indent)\n"
            inp.write_text(src)
            reference=run([sys.executable,"-I",str(inp)],isolate);checked(reference)
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path))
            inp.unlink()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True);checked(actual)
                assert actual.stdout==reference.stdout and actual.stderr==reference.stderr
                assert not (isolate/"must-not-exist").exists()
                total+=1
        rejects=[f"for e in P().get_examples({v!r}):\n    print(e.source)" for v in invalid]
        rejects.extend(["p=P()", "x=P().get_examples('>>> 1')", "for e in P(1).get_examples('>>> 1'):\n    print(e.source)",
                        "for e in P().get_examples('>>> 1',name='x'):\n    print(e.source)",
                        "s='>>> 1'\nfor e in P().get_examples(s):\n    print(e.source)",
                        "for e in P().get_examples('>>> 1'):\n    print(e.exc_msg)",
                        "for e in P().get_examples('>>> 1'):\n    e.source='x'",
                        "for e in P().get_examples('>>> 1'):\n    print(e)", "for e in P().get_examples('>>> 1'):\n    print(e==e)"])
        for src in rejects:
            inp.write_text(prefix+src+"\n")
            for mode in ("existing","new","stdout"):
                if mode=="existing": output.write_bytes(b"keep")
                else: output.unlink(missing_ok=True)
                args=[sys.executable,str(ROOT/"py2rust.py"),str(inp)]
                if mode!="stdout": args+=["-o",str(output)]
                result=run(args,path)
                assert result.returncode!=0 and not result.stdout,(src,result)
                assert (output.read_bytes()==b"keep") if mode=="existing" else not output.exists()
        print(f"PASS native {len(vectors)} vectors / {len(expected)} exact bytes each mode; {total} translated native executions; {3*len(rejects)} atomic rejects")

if __name__=="__main__":
    main()
