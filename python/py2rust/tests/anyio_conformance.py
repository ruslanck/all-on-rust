"""Pinned AnyIO 4.14.2 local synthetic coroutine conformance, no network."""
import argparse, hashlib, json, os, pathlib, random, stat, subprocess, sys, tempfile, zipfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
PINS={'anyio': {'version': '4.14.2', 'wheel': 'anyio-4.14.2-py3-none-any.whl', 'sha256': '9f505dda5ac9f0c8309b5e8bd445a8c2bf7246f3ce950121e45ea15bc41d1494', 'url': 'https://files.pythonhosted.org/packages/da/35/f2287558c17e29fafc8ef3daf819bb9834061cfa43bff8014f7df7f63bdc/anyio-4.14.2-py3-none-any.whl', 'requires_dist': ['exceptiongroup>=1.0.2; python_version < "3.11"', 'idna>=2.8', 'typing_extensions>=4.5; python_version < "3.13"', 'trio>=0.32.0; extra == "trio"'], 'members': {'anyio/__init__.py': '1e2b5421fcef0288d279a1d5989f6b167f24ff223adc6eacfe350bd900a17f85', 'anyio/from_thread.py': '258b1b68268807f222b7a90d86d5d2b5e246b783dc43b9dcab49c8a5c7a522b8', 'anyio/functools.py': '4f8252f085eafb1d52d0b6e8da8c05f25f5fcdad8aca93b5e3b40b7b2cf8723b', 'anyio/itertools.py': '415fbd9a7442af6c81a61f20d35405bcdf9b43f6257bef12975dd84b274194c2', 'anyio/lowlevel.py': 'fb9f78f3867a2b98c5ed7249847c581c82a7bc51ffb8078c865f5afc07da4872', 'anyio/py.typed': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'anyio/pytest_plugin.py': 'a5a32923f54c3507f66e2af42dfbe03295d28982681c3cd674a5154f2a079af4', 'anyio/to_interpreter.py': 'fe62e782b332f7b4cc47a55b5b863a6330d493d66e3dc40c3e592ec918770bd9', 'anyio/to_process.py': '8c7c3bbfa5c704d21f61ae83aa7a8a63482c468f1270e0a1f1fa35f5fa85be35', 'anyio/to_thread.py': '6d8b335b49420df4e62e75db01889cd391c47bf0e2ff451629a6e02f6bd4d13d', 'anyio/_backends/__init__.py': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'anyio/_backends/_asyncio.py': '78ad23f0f2343bbcb76d7f1c501b1a7e858ff30b1747eb333fa722c8fe0c9249', 'anyio/_backends/_trio.py': '8684d72fccc8f35bf8504f984ff72bd9fce1ff363598a766643de840799e4741', 'anyio/_core/__init__.py': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'anyio/_core/_asyncio_selector_thread.py': 'd8f77114cddcb34d8aa7a052a696ef9914fbabb6acade4d6e45801c44b1f941a', 'anyio/_core/_contextmanagers.py': '6089c109a6e211e4be51a3ff25dc5ad426850bbd444cf5bc1d94c720cf11b1cf', 'anyio/_core/_eventloop.py': '0726547890fd6a531f7324ec791a392334ced0896d12e97f1b2abd8aa4a3a839', 'anyio/_core/_exceptions.py': '39fccb3b86771e88354e78a96c89fbd9836d9286314b89475bd32a28378673cf', 'anyio/_core/_fileio.py': '8477f25746d70cbf91d99367227c2c7b79e64c0777e80233d5c071826030cc04', 'anyio/_core/_resources.py': '35b994e4ee545f7c44c800a7926617dbc166c1d97e7fe9f2d2d1f29b6e9ed30d', 'anyio/_core/_signals.py': '9a34c107685328d3d1954d088678a379079da563861110e23234a5250b05aee8', 'anyio/_core/_sockets.py': '1ed8e2487fb2cde865aa1fcba43dcf18869f0ee502c1df20b9e52e93930578d9', 'anyio/_core/_streams.py': '15ccc5c08803a6790ad1b3835895cca6c50961dbc00f4e24694686cc953c0cad', 'anyio/_core/_subprocesses.py': '33618273834a5c26c1fc6b44b242609dd88cd9bd154b434afe8866171ae2ecef', 'anyio/_core/_synchronization.py': '9203e4f3cf9e54e998fa90cdb3e45e45b7047a56356bb61ccee5413ec67073c0', 'anyio/_core/_tasks.py': 'cbdf6f462f8017312fea4caf230aabceeb2413634c88d22d5a7b961a4ede3abe', 'anyio/_core/_tempfile.py': '8c4db0e7d151177c91a38be39237d917661caac059bdceba556470ac91836069', 'anyio/_core/_testing.py': 'bbb30fa865f0a53c6a23b85c95274d037d33d861f5370db9f2ec0abf2fd17c18', 'anyio/_core/_typedattr.py': '3f8a33662927dfe0dba6861cbf28214bf14e60081b994c5ea14f3e2ffd3ba593', 'anyio/abc/__init__.py': 'ea65a1725fe919786b8195473ff4c27ccbc85c83a9f66ae810533dd1f60253f5', 'anyio/abc/_eventloop.py': '3aa5984848f44e6c0bff19e2089b77fe31c55acb8c93d4c793cb424c6b0a6a92', 'anyio/abc/_resources.py': '0eb62f90d375847e94befe7fe6e2b24af0ec9e49c65437bc14229f928d15b4df', 'anyio/abc/_sockets.py': '3a6543adf7a656f17d7392b5b6906043257a7e7e6fd17c821312c0a81386cfda', 'anyio/abc/_streams.py': 'ae74b0472fbacbcd133d0b485e2b792e330c894d420964b5a0c36c9894074538', 'anyio/abc/_subprocesses.py': '72e9803c94e4b4e42dc3adc8a86d250e9c99aaefe5d44125bd01cc8b02602f4f', 'anyio/abc/_tasks.py': '9be16d138a61c5e34810b486ec0dc7ed5533de303621be49d8921ec3cf8f4baa', 'anyio/abc/_testing.py': 'f5860cd805ec605bdfe0f2e3504afac91c43894781e506d8fe03a0d17fc2ea56', 'anyio/streams/__init__.py': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'anyio/streams/buffered.py': 'bbb8420fc48dad81dcbad1ba2b9c048b2d45f3cfa98b3823bc414cdb62aad82c', 'anyio/streams/file.py': 'ea3ba32369be409213aaa2856a6aeea57fc336c53bcb6173de898b67138bb98d', 'anyio/streams/memory.py': '66629608ba7222d3825e6bc2413f8bf08c891cd15a07e39525bae7f3c09a328d', 'anyio/streams/stapled.py': '983345f468f875e5df3ae292666824106f901316002801a36011dbaecfab25a4', 'anyio/streams/text.py': '05c540189c35551bed22a9effa8d116f4a701fba7cbf096f976d711eae76d9a8', 'anyio/streams/tls.py': '1afb3ef983a81717329fe85a9173a23ccf07f9a129f27b14ea4f6b4eb2aa240e', 'anyio-4.14.2.dist-info/licenses/LICENSE': '5361ac9dc58f2ef5fd2e9b09c68297c17f04950909bbc8023bdb82eacf22c2b0', 'anyio-4.14.2.dist-info/METADATA': 'c5e6fc4dfd833319913b287be7a30d9935e9208c7ef917630621855aaac4d419', 'anyio-4.14.2.dist-info/WHEEL': '2b6eb4118ce7cd7b09601406aa623c553c4476265836f0d9c16f5c061f7efcc0', 'anyio-4.14.2.dist-info/entry_points.txt': 'fdde98bbaba269998d7b40b2768c22ac4f429a0ef350bda0d3cb50a684b742f7', 'anyio-4.14.2.dist-info/scm_file_list.json': 'c034971aff04867e595b906107e465680735eb363f39f3b6eeaae531f30c672f', 'anyio-4.14.2.dist-info/scm_version.json': '2a0694c77d52c9aa8615014aa46dc53bd90293eca038a4bb51fd32939e8ecda6', 'anyio-4.14.2.dist-info/top_level.txt': '420952322597f3fe5da685401081dd118cefa8531d4985a60a3ead630d884e44', 'anyio-4.14.2.dist-info/RECORD': '5b200e3b20a42ce3acf7c2089a5d1e0f50a709c5e9f6a533ed30972d8659c960'}}, 'idna': {'version': '3.22', 'wheel': 'idna-3.22-py3-none-any.whl', 'sha256': '31a31af1332d71003834bba75d6ace36b5c68932a27e803d745d3fb0e78988e4', 'url': 'https://files.pythonhosted.org/packages/30/a7/caf58945e4b58d65a2e1600a58874c054186ed409c4ea39de423a0862dcb/idna-3.22-py3-none-any.whl', 'requires_dist': ['ruff>=0.16.0; extra == "all"', 'mypy>=1.11.2; extra == "all"', 'ty>=0.0.37; extra == "all"', 'pytest>=8.3.2; extra == "all"', 'hypothesis>=6.141.1; extra == "all"', 'coverage>=7.10.0; extra == "all"'], 'members': {'idna/__init__.py': '8514c3ed53136a3596ebdf512fa487bbdd7da5a99adcaed82e0363d2c306d3af', 'idna/__main__.py': 'e0930aeba5a3e2e2d94ca6c5fac4f72c0c4eb2be9bba283becf98e909091471c', 'idna/cli.py': '2e01972a25e67afdfba5d824013c01e808893916539c0db33f72f37c42b8896a', 'idna/codec.py': '217023affbef771edcd8619a16a7881b9faac4ea2082f09e17500d589535eb92', 'idna/compat.py': '4ff7995ce52dd1be5381ae7a70fc9b42ef420982b41532b599d88f6fdea76bc0', 'idna/core.py': '33d9a160f0df1e79fba6a574e57212f37f990f66cbdcc55051ca1184f8721aab', 'idna/idnadata.py': '23a9a8c1d15de9c634d0bf213d779810f485083fe1b0f7e09044ad04a69cc7eb', 'idna/intranges.py': '838f6c70b4a4a89b4084b98e3836bb8551eb8928e66fad2d893b04a287097412', 'idna/package_data.py': '99d2a05be2030ea9d202f8c3680dbec093fe914c8c3ca6fa42022577d05fc0d6', 'idna/py.typed': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'idna/uts46data.py': '770e849bfa156c71828a89440a57fe9aea70735f103ae4616ee4f682e13d6c00', 'idna-3.22.dist-info/entry_points.txt': 'ec7de718e1daa778e72c4e5eeeaed8c2bf55abc6b107b5888f9f82ff8376be1c', 'idna-3.22.dist-info/licenses/LICENSE.md': '1a9a4f0e3d479a27240ddd59a9137a66ab4a0f9dfdc8ca6188cc0bfd85187f04', 'idna-3.22.dist-info/WHEEL': 'acb244f0e2cf0596f3eedab1b35c83fb003e0036b511ce4fb9853e63f3cd5832', 'idna-3.22.dist-info/METADATA': 'cd6f4b1f0b35d68da5da0e00fafbc5880c3624709bc4cf77759b34e3608e0416', 'idna-3.22.dist-info/RECORD': '504b26705efffa761d7aa04561bb38e23e2bb9dfb7112e79bc014dbfc2dbda67'}}, 'typing-extensions': {'version': '4.16.0', 'wheel': 'typing_extensions-4.16.0-py3-none-any.whl', 'sha256': '481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8', 'url': 'https://files.pythonhosted.org/packages/49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/typing_extensions-4.16.0-py3-none-any.whl', 'requires_dist': None, 'members': {'typing_extensions.py': '4040ca1a1ecbee00d1385c12a93084d1c5bd46f0b774f07e5ae7e91c4f55e696', 'typing_extensions-4.16.0.dist-info/licenses/LICENSE': '3b2f81fe21d181c499c59a256c8e1968455d6689d269aa85373bfb6af41da3bf', 'typing_extensions-4.16.0.dist-info/WHEEL': '1b68144734c4b66791f27add5d425f3620775585718a03d0f9b110ba3a4d88db', 'typing_extensions-4.16.0.dist-info/METADATA': 'b05084ca1d50879865178d9fff9fabeab61bdfb1f361bfbde95421ffc8f9be46', 'typing_extensions-4.16.0.dist-info/RECORD': '44dcf97810bea7b84bcd83890b6674bbcc2f4c5ef899a4887f15d524bdf6bb97'}}}
DIRECT='mod py_rt {\n    pub type Pos=(usize,usize);\n    pub fn fail(_pos:Pos,msg:&str)->! { eprintln!("{msg}"); std::process::exit(1); }\n}\nmod py_anyio {\n// Single-task local executor for the fixed AnyIO asyncio backend subset.\n// Only generated pure coroutines and 1..16 SleepZero futures are supported.\nuse crate::py_rt::{fail, Pos};\nuse std::future::Future;\nuse std::pin::Pin;\nuse std::sync::{Arc, atomic::{AtomicBool, Ordering}};\nuse std::task::{Context, Poll, Wake, Waker};\nstruct WakeFlag(AtomicBool);\nimpl Wake for WakeFlag {\n    fn wake(self: Arc<Self>) { self.0.store(true, Ordering::Relaxed); }\n    fn wake_by_ref(self: &Arc<Self>) { self.0.store(true, Ordering::Relaxed); }\n}\npub fn run<F: Future>(future: F, pos: Pos) -> F::Output {\n    let flag=Arc::new(WakeFlag(AtomicBool::new(true)));\n    let waker=Waker::from(flag.clone());\n    let mut cx=Context::from_waker(&waker);\n    let mut future=std::pin::pin!(future);\n    for _ in 0..17 {\n        if !flag.0.swap(false,Ordering::Relaxed) {\n            fail(pos,"AnyIO pending task did not self-wake");\n        }\n        if let Poll::Ready(value)=future.as_mut().poll(&mut cx) {\n            return value;\n        }\n    }\n    fail(pos,"AnyIO executor exceeds 16 checkpoints")\n}\npub struct SleepZero(bool);\nimpl Future for SleepZero {\n    type Output=();\n    fn poll(mut self: Pin<&mut Self>, cx:&mut Context<\'_>)->Poll<()> {\n        if self.0 { Poll::Ready(()) } else {\n            self.0=true;\n            cx.waker().wake_by_ref();\n            Poll::Pending\n        }\n    }\n}\npub fn sleep_zero()->SleepZero { SleepZero(false) }\n\n}\nuse std::future::{Future,pending};\nuse std::pin::Pin;\nuse std::sync::{Arc,atomic::{AtomicUsize,Ordering}};\nuse std::task::{Context,Poll};\nstruct Wrapped<F> {inner:Pin<Box<F>>,polls:Arc<AtomicUsize>}\nimpl<F:Future> Future for Wrapped<F> {\n    type Output=F::Output;\n    fn poll(mut self:Pin<&mut Self>,cx:&mut Context<\'_>)->Poll<Self::Output>{\n        self.polls.fetch_add(1,Ordering::Relaxed);\n        self.inner.as_mut().poll(cx)\n    }\n}\nasync fn count(n:usize,v:i128)->i128 {\n    for _ in 0..n {py_anyio::sleep_zero().await;}\n    v\n}\nfn main(){\n    match std::env::args().nth(1).as_deref(){\n        Some("pending")=>{py_anyio::run(pending::<()>(),(1,1));},\n        Some("budget")=>{py_anyio::run(count(17,0),(1,1));},\n        None=>{\n            for n in 1..=16 {for v in [-1000000,0,1000000] {\n                let polls=Arc::new(AtomicUsize::new(0));\n                let got=py_anyio::run(Wrapped{inner:Box::pin(count(n,v)),polls:polls.clone()},(1,1));\n                assert_eq!(v,got);assert_eq!(polls.load(Ordering::Relaxed),n+1);\n                println!("{n} {got} {}",polls.load(Ordering::Relaxed));\n            }}\n        },\n        _=>panic!("invalid synthetic mode")\n    }\n}\n'
HEAD="import anyio as A\nfrom anyio import sleep as pause, run as go\n"
SAMPLE=HEAD+"async def job(n: int)->int:\n    await pause(0)\n    await A.sleep(0)\n    return n+2\nprint(go(job,3,backend='asyncio'))\n"
BAD=[
 "go(job())","go(job,1,2)","go(job)","go(job,True)","go(job,0.0)","go(job,1000001)","go(job,-1000001)",
 "go(job,1,backend='trio')","go(job,1,backend_options={})","go(job,1,backend='asyncio',backend_options={})",
 "go(job,1,backend=kind)","go(job,1,**{})","go(job,*[1])","go(7,1)","A.sleep(0)","job(1)","x=job","x=go",
 "A.create_task_group()","A.sleep_forever()","A.run(job,1,func=job)","n=1\nprint(go(job,n))",
 "from anyio import sleep_forever","import anyio as print","from anyio import run as __builtins__",
 "async def other()->None:\n    go(job,1)",
 "__builtins__=None\nprint(go(job,1))","int=1\nprint(go(job,1))",
]
PREFIX=HEAD+"async def job(n:int)->int:\n    await pause(0)\n    return n\n"
BAD_SOURCE=[PREFIX+s+"\n" for s in BAD]
for e in ("pause(1)","pause(-0)","pause(False)","pause(0.0)","pause(delay=0)","pause(0,0)","pause(*[0])","pause()",
          "A.sleep_forever()","job()","go(job,1)","pause"):
    BAD_SOURCE.append(HEAD+"async def job()->None:\n    await "+e+"\n")
for body in ("    await pause(0)\n    print(1)\n    return 0\n",
             "    if True:\n        await pause(0)\n    return 0\n",
             "    await pause(0)\n    return 1000001\n",
             "    await pause(0)\n    return n+n\n",
             "    await pause(0)\n    return n*2\n",
             "    await pause(0)\n    return True\n",
             "    await pause(0)\n",
             "    await pause(0)\n"*17+"    return n\n"):
    BAD_SOURCE.append(HEAD+"async def job(n:int)->int:\n"+body)
for signature in ("job(n:bool)->int","job(n:int=1)->int","job(n)->int","job(n:int,*,x:int)->int",
                  "job(n:int, *x:int)->int","job(n:int, **x:int)->int","job(n:int,a:int,b:int,c:int,d:int)->int",
                  "job(n:int)->str","job(n:int)"):
    BAD_SOURCE.append(HEAD+"async def "+signature+":\n    await pause(0)\n    return n\n")
BAD_SOURCE.append("import asyncio\n"+PREFIX+"print(asyncio.run(job(1)))\n")
BAD_SOURCE.append("import asyncio as B\n"+HEAD+"async def job(n:int)->int:\n    await B.sleep(0)\n    return n\nprint(go(job,1))\n")
def check(p):
    assert p.returncode==0,(p.args,p.stderr.decode(errors="replace")[-2000:])
    return p
def run(args,cwd,mode="normal"):
    env=dict(os.environ)
    for k in ("PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE"):env.pop(k,None)
    if mode=="native": env.update(PATH="",LANG="C.UTF-8",LC_ALL="C.UTF-8",TZ="UTC")
    return subprocess.run(list(map(str,args)),cwd=cwd,env=env,capture_output=True,timeout=120)
def unpack(wheels,reference):
    for pin in PINS.values():
        p=wheels/pin['wheel'];assert hashlib.sha256(p.read_bytes()).hexdigest()==pin['sha256']
        with zipfile.ZipFile(p) as z:
            seen={}
            for item in z.infolist():
                q=pathlib.PurePosixPath(item.filename);assert not q.is_absolute() and ".." not in q.parts and not stat.S_ISLNK(item.external_attr>>16)
                if item.is_dir():continue
                data=z.read(item);seen[item.filename]=hashlib.sha256(data).hexdigest()
                target=reference.joinpath(*q.parts);target.parent.mkdir(parents=True,exist_ok=True)
                if target.exists():assert target.read_bytes()==data
                else:target.write_bytes(data)
            assert seen==pin['members']
def generated(rng):
    for g in range(8):
        out=[HEAD]
        for c in range(8):
            n=(g*8+c)%17
            n=max(1,n)
            argcount=(g+c)%5
            names=[f"x{i}" for i in range(argcount)]
            nonetype=(g+c)%7==0
            sig=", ".join(k+":int" for k in names)
            out.append(f"async def f{c}({sig})->{'None' if nonetype else 'int'}:\n")
            for i in range(n):
                out.append("    await "+("pause" if (g+c+i)%2 else "A.sleep")+"(0)\n")
            if nonetype:
                if c%2:out.append("    return None\n")
                continue
            arg=names[c%len(names)] if names else None
            lit=rng.choice([-1000000,1000000,0,rng.randint(-1000000,1000000)])
            value=str(lit) if not arg else (arg if c%3==0 else f"{arg} {'+' if c%3==1 else '-'} ({lit})")
            out.append(f"    return {value}\n")
        for c in range(8):
            argcount=(g+c)%5
            for k in range(6):
                args=[rng.choice([-1000000,1000000,0,rng.randint(-1000000,1000000)]) for _ in range(argcount)]
                call=f"{'go' if k%2 else 'A.run'}(f{c}"+''.join(f", {v}" for v in args)+( ", backend='asyncio'" if k%3==0 else "")+")"
                out.append(f"print({call})\n")
        yield ''.join(out)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--wheels",type=pathlib.Path,required=True)
    parser.add_argument("--rustc",default=os.environ.get("RUSTC","rustc"))
    p=parser.parse_args()
    assert sys.version_info[:3]==(3,12,16)
    with tempfile.TemporaryDirectory() as d:
        path=pathlib.Path(d); ref=path/"reference";ref.mkdir();unpack(p.wheels,ref)
        src=path/"test.py"; rs=path/"test.rs"; binary=path/"program"; empty=path/"native";empty.mkdir()
        oracle=path/"oracle.py";oracle.write_text("import sys,importlib.metadata as m\nfrom pathlib import Path\nsys.path.insert(0,sys.argv[1])\nimport anyio\nassert m.version('anyio')=='4.14.2'\nassert Path(anyio.__file__).is_relative_to(Path(sys.argv[1]))\nexec(compile(Path(sys.argv[2]).read_text(),sys.argv[2],'exec'),{})\n")
        output=b""; fixtures=[SAMPLE,*generated(random.Random(286))]
        for source in fixtures:
            src.write_text(source)
            expected=check(run([sys.executable,"-I",oracle,ref,src],path));assert expected.stderr==b""
            check(run([sys.executable,"-I",ROOT/"py2rust.py",src,"-o",rs],path))
            rust=rs.read_bytes();assert b"mod py_anyio {" in rust and b"py_anyio::sleep_zero().await" in rust and b"py_anyio::run(" in rust
            src.unlink()
            for flags in ([],["-O"]):
                check(run([p.rustc,"--edition=2021",*flags,rs,"-o",binary],path))
                actual=check(run([binary],empty,"native"));assert actual.stdout==expected.stdout and not actual.stderr,(source,actual.stdout,expected.stdout)
            output+=expected.stdout
        for source in BAD_SOURCE:
            src.write_text(source)
            for mode in ("stdout","new","old"):
                rs.unlink(missing_ok=True)
                if mode=="old":rs.write_bytes(b"// preserved\n")
                conv=run([sys.executable,"-I",ROOT/"py2rust.py",src]+([] if mode=="stdout" else ["-o",rs]),path)
                assert conv.returncode and not conv.stdout and b"test.py:" in conv.stderr,(source,conv.stderr)
                if mode=="old":assert rs.read_bytes()==b"// preserved\n"
                else:assert not rs.exists()
        direct=path/"direct.rs";direct.write_text(DIRECT)
        expected_direct="".join(f"{n} {v} {n+1}\n" for n in range(1,17) for v in (-1000000,0,1000000)).encode()
        for flags in ([],["-O"]):
            check(run([p.rustc,"--edition=2021",*flags,direct,"-o",binary],path))
            actual=check(run([binary],empty,"native"));assert actual.stdout==expected_direct and not actual.stderr
            for mode,error in (("pending",b"AnyIO pending task did not self-wake"),("budget",b"AnyIO executor exceeds 16 checkpoints")):
                actual=run([binary,mode],empty,"native");assert actual.returncode==1 and not actual.stdout and actual.stderr==error+b"\n"
        print(f"Native executor: 48 direct values and exact poll counts, 2 guard failures per debug/-O mode, SHA256 {hashlib.sha256(expected_direct).hexdigest()}")
        print(f"{len(fixtures)} actual CLI fixtures, {len(fixtures)*2} Rust debug/-O binaries, {len(output.splitlines())} projections, {len(output)} bytes, SHA256 {hashlib.sha256(output).hexdigest()}, {len(BAD_SOURCE)*3} atomic rejections; {sum(len(v['members']) for v in PINS.values())} pinned wheel members")
if __name__=="__main__":main()
