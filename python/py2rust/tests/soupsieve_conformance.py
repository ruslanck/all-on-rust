"""Pinned soupsieve4.1.6 + bs4 4.15.0 restricted tag.class tests against native Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PINS={
"beautifulsoup4-4.15.0-py3-none-any.whl":"d6f88de62e1d4e38ecb1077eb9724cd0eff29d2a08ca16a401e9b9e93f117cf9",
"soupsieve-4.1.6-py3-none-any.whl":"85558f511c7d71e6695637939f3ff5997d54100abeca44df0d02903fe9368808",
"typing_extensions-4.16.0-py3-none-any.whl":"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import bs4 as b\nfrom bs4 import BeautifulSoup as B\nimport soupsieve as s\nfrom soupsieve import select as sel\n"
TAGS=["div","span","section","article","main","p","b","i","em","strong","ul","ol","li","h1","h2","h3","h4","h5","h6","a"]
CLASSES=["note","Note","_x","x-y","note1","a","A","x"*64]
TEXT=[""," ","\r\n\t"," \f ","\r","\n","Русский🦀é","><".replace("<","_"),'a > "b"',"\u0085\u00a0\u202f","\ud7ff\ue000\ufffe\U0010ffff","e\u0301","\ufeff","x \r\ny","\u2028\u2029"]
WS=[" ","\t","\n","\r\n","\f","\u0085","\u00a0","\u2003","\u2028","\u3000"]
def docs():
    yield from [
        ("div.note",""),
        ("div.note","just plain text"),
        ("div.note","<div class='note'></div>"),
        ("div.note","<div class='note'><div class='note'>inner</div>tail</div><div class='note'>next</div>"),
        ("div.note","<div class='Note note2'>not matched</div><div class='x\u0085note'>hit</div>"),
        ("div.note","<div class='note'><span> x </span> \n <span>y</span>  </div>"),
        ("div.note","<div id='a>b' class='note note'>first\r\ntext</div>"),
        ("span._x","<span class='_x'>\u2028</span>"),
        ("h6.A","<h6 class='A'>\r\n\f</h6>"),
        ("div.note","<div class='note'>"+("<span>"*31)+"x"+("</span>"*31)+"</div>"),
        ("div.note", "<div class='note'>"+"<b></b>"*4095+"</div>"),
        ("div.note","<div class='note'>"+'x'*65512+"</div>"),
        ("div.note","<div class='note'>"+'é'*32756+"</div>"),
        ("div.note","<div class='note' "+" ".join(f'k{i}="v{i}"' for i in range(31))+">ok</div>"),
        ("div."+'x'*64,"<div class='"+'x'*64+"'>"+'Ж'+"</div>"),
        ("div.note","<div class='note' abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyzabcdefghijkl='z'>x</div>"),
    ]
    rng=random.Random(1712026)
    def element(depth,force=None):
        tag,key=force if force else (rng.choice(TAGS),rng.choice(CLASSES))
        cls=rng.choice([key,key,key, "no", "other"])
        if rng.randrange(3)==0: cls=rng.choice(CLASSES)+rng.choice(WS)+cls+rng.choice(WS)+cls
        quote=rng.choice(["'",'"'])
        attrs=[("class",cls),("id","v > quoted"),("data-x",rng.choice(TEXT).replace(quote,"q"))]
        rng.shuffle(attrs)
        start="<"+tag
        for k,v in attrs:
            start+=rng.choice([" ","\t","\r\n","\f"])+k+rng.choice(["="," = ","\t=\n"])+quote+v.replace(quote,"q")+quote
        start+=rng.choice([""," ","\t","\f"])+">"
        body=rng.choice(TEXT)
        if depth<4:
            for j in range(rng.randrange(4)):
                body+=element(depth+1)+rng.choice(TEXT)
        return start+body+"</"+tag+rng.choice([""," ","\t","\n"])+">"
    for i in range(480):
        tag,key=rng.choice(TAGS),rng.choice(CLASSES)
        doc=rng.choice(TEXT)+element(1,(tag,key))+rng.choice(TEXT)
        if i%3==0:doc+=element(1,(tag,key))+rng.choice(TEXT)
        yield tag+"."+key,doc

def fixture(rows,counts,offset=0):
    out=[]
    for i,((selector,doc),count) in enumerate(zip(rows,counts)):
        f='s.select' if (i+offset)%2 else 'sel'
        bs='B' if (i+offset)%3 else 'b.BeautifulSoup'
        call=f"{f}({selector!r},{bs}({doc!r},'html.parser'))"
        out.append(f"print(len({call}))")
        if count:
            out.append(f"print({call}[0].get_text(),{call}[-1].get_text())")
            if count>2:out.append(f"print({call}[{count//2}].get_text())")
    return HEADER+'\n'.join(out)+'\n'

def rejects():
    bad=[
        '<div class="note">','<div class="note"></span>','<div/><div></div>','<br>','<hr/>',
        '<DIV class="note"></DIV>','<div Class="note"></div>',
        '<div class=note></div>','<div class="note" class="x"></div>','<div class="note"id="x"></div>',
        '<div xmlns="x"></div>','<div a:b="x"></div>','<div x="<"></div>',
        '<div x="a></div>','<div x></div>','<div><span></div></span>',
        '<div><!--comment--></div>','<!DOCTYPE html><div></div>','<?x?><div></div>',
        '<div>&amp;</div>','<div class="n&#111;te"></div>','<div class="a&b"></div>',
        '<script>x</script>','<style>y</style>','<pre>z</pre>','<textarea>x</textarea>',
        '<div class="note">\0</div>','<div class="note">\x7f</div>','<div class="x\x1cnote"></div>','<div class="x\vnote"></div>',
        '<div class="note">\ud800</div>','<div class="note">a < b</div>','<div class="note">a</div> <',
        '<div>'+'<b>'*32+'</b>'*32+'</div>',
        '<div>'+'<b></b>'*4096+'</div>',
        '<div '+' '.join(f'k{i}="v"' for i in range(33))+'></div>',
        '<div '+'k'*65+'="v"></div>',
        '<div class="note">'+'x'*65536+'</div>',
        '<div class="note">'+'é'*32768+'</div>',
    ]
    out=[f'len(sel("div.note", B({d!r},"html.parser")))' for d in bad]
    out += [f'len(sel({x!r},B("<div class=\\"note\\"></div>","html.parser")))' for x in (
        '', 'div', '.note','DIV.note','div.Note extra','div.note span','div > span.note','div.note,span.note','div#note',
        'div.note:hover','div.note[x]','* .note','div._','div.1','div.-x','div.x'*10,'div.'+'a'*65,'div.я','div.\\note','div.note ')]
    # div._ is in grammar and valid, remove it from negative cases.
    out=[x for x in out if "sel('div._'" not in x]
    good='sel("div.note",B("<div class=\\"note\\">a</div>","html.parser"))'
    out += [
        good, f'x={good}', f'{good}[0]', f'{good}[1].get_text()',f'{good}[-2].get_text()',
        f'{good}[True].get_text()',f'{good}[:].get_text()',f'{good}[0].get_text(strip=True)',
        f'{good}[0].get_text(" ")',f'{good}[0].text',f'{good}[0].attr',
        'len(sel("div.note",B("x","html.parser"))[0].get_text())',
        'len(sel("div.note", B("x","lxml")))',
        'len(sel("div.note",B("x",features="html.parser")))',
        'len(sel("div.note",B("x","html.parser",1)))',
        'len(sel("div.note",B("x","html.parser"),limit=1))',
        'len(sel("div.note",B("x","html.parser"),1))','len(sel())',
        'len(sel("div.note",soup))',
        'x="div.note"\nlen(sel(x,B("","html.parser")))',
        'x="a"\nlen(sel("div.note",B(x,"html.parser")))',
        'len(sel("div.note", B(open("MUST_NOT_EXIST","w"),"html.parser")))',
        'len(sel("div.note",B(b"x","html.parser")))',
        'from soupsieve import compile','from soupsieve import *',
        'import soupsieve as len','from soupsieve import select as __builtins__',
        'sel=1','s=1','B=1','b=1',
    ]
    return out

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True,help="soupsieve wheel; exact bs4 and typing_extensions wheels alongside")
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args();wheel=args.reference.resolve();assert wheel.name=="soupsieve-4.1.6-py3-none-any.whl"
    wheels=[wheel.parent/n for n in PINS]
    for w in wheels:assert hashlib.sha256(w.read_bytes()).hexdigest()==PINS[w.name]
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    all_docs=list(docs());total=runs=atomic=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-soupsieve-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":os.pathsep.join(map(str,wheels))}
        probe=run([sys.executable,'-S','-c',"import bs4,soupsieve,typing_extensions,sys; print(bs4.__version__,soupsieve.__version__); assert all(any(w in m.__file__ for w in sys.argv[1:]) for m in (bs4,soupsieve,typing_extensions))",*wheels],folder,refenv);require(probe);assert probe.stdout==b'4.15.0 4.1.6\n'
        src.write_text("import bs4,soupsieve,json\ndocs="+repr(all_docs)+"\nprint(json.dumps([len(soupsieve.select(p,bs4.BeautifulSoup(d,'html.parser'))) for p,d in docs]))\n",encoding='utf-8')
        oracle=run([sys.executable,'-S',src],folder,refenv);require(oracle)
        import json
        counts=json.loads(oracle.stdout)
        offset=0
        while offset<len(all_docs):
            count=1 if len(all_docs[offset][1])>10000 else 12
            batch=all_docs[offset:offset+count]
            src.write_text(fixture(batch,counts[offset:offset+count],offset),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_soupsieve' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(offset,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
            offset+=len(batch)
        for stmt in rejects():
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt[:200],arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                atomic+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in HEADER.splitlines():
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b)
            assert a.stdout==b.stdout and b'mod py_soupsieve' not in b.stdout
    print(f'PASS soupsieve: {len(all_docs)} reference HTML documents, {sum(counts)} selected elements, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {atomic} atomic rejects, 4 inert imports')

if __name__=='__main__':main()
