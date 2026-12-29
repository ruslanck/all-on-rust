#!/usr/bin/env python3
"""Differential local fixture tests against pinned aiodns and pycares, never DNS."""
import argparse, hashlib, pathlib, random, stat, subprocess, sys, tempfile, zipfile
PINS={
 'aiodns-4.0.4-py3-none-any.whl':'c24dd605bac70a1676ce503f967a98483ff163507198557d8e9db16267e6cfd2',
 'pycares-5.0.0-cp312-cp312-manylinux_2_26_x86_64.manylinux_2_28_x86_64.whl':'2bc93047630e3e6f4f4350bd69ce0fa8aea8f05ffd822b45efee3e0157496d54',
 'cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl':'c1453022f490d2459a11819d83ad1d586e9ff65a12ac3e705ffebd46d3685dcf',
 'pycparser-3.12-py3-none-any.whl':'a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e',
}
TEMPLATE='''import asyncio
import aiodns
import pycares
import warnings
from unittest.mock import Mock, patch

async def demo():
    channel = Mock()
    channel.query.side_effect = lambda name, qtype, callback: callback(pycares.DNSResult([RECORDS], [], []), None)
    with patch.object(aiodns.DNSResolver, "_make_channel", return_value=(False, channel)):
        resolver = aiodns.DNSResolver()
        result = await resolver.query(HOST, "A")
        print(len(result))
        for record in result:
            print(record.host, record.ttl)
        await resolver.close()
    channel.query.assert_called_once()
    channel.cancel.assert_called_once()
    channel.close.assert_called_once()

warnings.simplefilter("ignore", DeprecationWarning)
asyncio.run(demo())
'''
def source(host, pairs):
 return TEMPLATE.replace('RECORDS',', '.join(f'pycares.DNSRecord(name, pycares.QUERY_TYPE_A, pycares.QUERY_CLASS_IN, {ttl}, pycares.ARecordData({ip!r}))' for ip,ttl in pairs)).replace('HOST',repr(host))
SAMPLE=source('demo.invalid',[('192.0.2.1',60),('198.51.100.2',4294967295)])
EXPECTED='2\n192.0.2.1 60\n198.51.100.2 4294967295\n'
BAD=[
 SAMPLE.replace('demo.invalid','example.com'), SAMPLE.replace('demo.invalid','-demo.invalid'),SAMPLE.replace('demo.invalid','a'*64+'.invalid'),
 SAMPLE.replace('192.0.2.1','192.0.2.01'), SAMPLE.replace('192.0.2.1','192.0.2.256'), SAMPLE.replace('192.0.2.1','::1'),
 SAMPLE.replace('4294967295','4294967296'), SAMPLE.replace('4294967295','-1'), SAMPLE.replace('4294967295','True'),
 SAMPLE.replace('"A")','"AAAA")'), SAMPLE.replace('return_value=(False, channel)','return_value=(True, channel)'),
 SAMPLE.replace('with patch.object(aiodns.DNSResolver, "_make_channel", return_value=(False, channel)):', 'if True:'),
 SAMPLE.replace('await resolver.close()','pass'), SAMPLE.replace('print(record.host, record.ttl)','print(open("MUST_NOT_EXIST", "w"))'),
 SAMPLE.replace('channel = Mock()','channel = open("MUST_NOT_EXIST", "w")'), SAMPLE.replace('callback: callback','callback: print'),
 SAMPLE.replace('pycares.QUERY_CLASS_IN','pycares.QUERY_CLASS_ANY'), SAMPLE.replace('pycares.QUERY_TYPE_A','pycares.QUERY_TYPE_AAAA'),
 SAMPLE.replace('pycares.ARecordData(\'192.0.2.1\')','pycares.ARecordData(open("MUST_NOT_EXIST", "w"))'),
 SAMPLE.replace('"ignore", DeprecationWarning','"default", DeprecationWarning'),
 SAMPLE+'print(1)\n', source('demo.invalid',[]), source('demo.invalid',[('192.0.2.1',1)]*65),
 'import aiodns\naiodns.DNSResolver()\n', 'from aiodns import DNSResolver\nDNSResolver()\n', 'import aiodns as a\na.DNSResolver()\n',
 'from aiodns import *\n', 'import aiodns\nimport pycares\npycares.Channel()\n',
]
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,cwd,env=None):return subprocess.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,timeout=120)
DIRECT='''mod py_rt { pub fn fail(_: (usize,usize), text:&str)->! {eprintln!("{}",text);std::process::exit(1)} }
mod py_aiodns { include!("NATIVE"); }
use py_aiodns::*;
fn main(){
 let loc=(1,1);
 let args:Vec<_>=std::env::args().collect();
 if args.len()>1 { match args[1].as_str(){
  "ip"=>{let _=FakeChannel::from_records(&[("01.2.3.4",1)],loc);},
  "empty"=>{let _=FakeChannel::from_records(&[],loc);},
  "ttl"=>{let _=FakeChannel::from_records(&[("192.0.2.1",4294967296)],loc);},
  "name"=>{let mut ch=FakeChannel::from_records(&[("192.0.2.1",1)],loc);let _=ch.query("example.com",loc);},
  "close"=>{let mut ch=FakeChannel::from_records(&[("192.0.2.1",1)],loc);ch.close(loc);},
  "twice"=>{let mut ch=FakeChannel::from_records(&[("192.0.2.1",1)],loc);let _=ch.query("demo.invalid",loc);let _=ch.query("demo.invalid",loc);},
  _=>unreachable!() } return; }
 for n in 1..=64 {let owned:Vec<_>=(0..n).map(|i|(format!("192.0.2.{}",i), i as u64*12345)).collect();
  let records:Vec<_>=owned.iter().map(|(ip,t)|(ip.as_str(),*t)).collect();
  let mut ch=FakeChannel::from_records(&records,loc); let values=complete(ch.query("demo.invalid",loc),loc);
  println!("{}",values.len());for v in values {println!("{} {}",v.host,v.ttl);}ch.close(loc);ch.check(loc);
 }
}
'''
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--wheel-dir',required=True,type=pathlib.Path);parser.add_argument('--rustc',required=True,type=pathlib.Path);args=parser.parse_args()
 converter=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py';rustc=args.rustc.resolve()
 with tempfile.TemporaryDirectory(prefix='aor-aiodns-') as name:
  d=pathlib.Path(name);ref=d/'reference';ref.mkdir();members=0
  for fname,digest in PINS.items():
   f=args.wheel_dir.resolve()/fname;assert sha(f.read_bytes())==digest
   with zipfile.ZipFile(f) as z:
    for m in z.infolist():
     assert not pathlib.PurePosixPath(m.filename).is_absolute() and '..' not in pathlib.PurePosixPath(m.filename).parts
     if m.is_dir():continue
     assert not stat.S_ISLNK(m.external_attr>>16)
     target=ref/m.filename;assert not target.exists();target.parent.mkdir(parents=True,exist_ok=True)
     payload=z.read(m);target.write_bytes(payload);assert target.read_bytes()==payload;members+=1
  assert members==65
  env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  r=random.Random(290);fixtures=[SAMPLE]+[source(('A'*63 if n==64 else 'test-1')+'.invalid',[(('.'.join(str(r.randrange(256)) for j in range(4))),r.choice([0,4294967295,r.randrange(2**32)])) for i in range(n)]) for n in [1,2,4,8,16,32,63,64]]
  fixtures += [source('dup.invalid',[('0.0.0.0',0),('255.255.255.255',4294967295),('0.0.0.0',0)])]
  out=b'';p=d/'case.py';rs=d/'case.rs';bin=d/'case'
  # Explicitly poison the real Channel constructor in the trusted differential harness.
  launcher='import sys,runpy;sys.path.insert(0,sys.argv[1]);import aiodns,pycares;from unittest.mock import patch; assert aiodns.__version__=="4.0.4" and pycares.__version__=="5.0.0";assert aiodns.__file__.startswith(sys.argv[1]+"/") and pycares.__file__.startswith(sys.argv[1]+"/");\nwith patch.object(pycares,"Channel",side_effect=AssertionError("real channel forbidden")):\n runpy.run_path(sys.argv[2],run_name="__main__")'
  for src in fixtures:
   p.write_text(src);ref_result=run([sys.executable,'-I','-c',launcher,ref,p],d)
   assert ref_result.returncode==0 and ref_result.stderr==b'',(src,ref_result)
   out+=ref_result.stdout
   code=run([sys.executable,'-I',converter,p,'-o',rs],d);assert code.returncode==0,(src,code.stderr)
   assert b'mod py_aiodns' in rs.read_bytes()
   for flags in ([],['-O']):
    comp=run([rustc,'--edition=2021','-Awarnings',*flags,rs,'-o',bin],d);assert comp.returncode==0,comp.stderr
    actual=run([bin],d,env);assert actual.returncode==0 and actual.stderr==b'' and actual.stdout==ref_result.stdout,(src,actual,ref_result)
  for src in BAD:
   p.write_text(src)
   for mode in ('stdout','fresh','old'):
    rs.unlink(missing_ok=True)
    if mode=='old':rs.write_bytes(b'// keep\n')
    actual=run([sys.executable,'-I',converter,p]+([] if mode=='stdout' else ['-o',rs]),d)
    assert actual.returncode!=0 and actual.stdout==b'' and not (d/'MUST_NOT_EXIST').exists(),(src,mode,actual)
    if mode=='old':assert rs.read_bytes()==b'// keep\n'
    else:assert not rs.exists()
  import json
  direct=d/'direct.rs';direct.write_text(DIRECT.replace('"NATIVE"',json.dumps(str(converter.parent/'native/aiodns.rs'))))
  expected=''.join(str(n)+'\n'+''.join(f'192.0.2.{i} {i*12345}\n' for i in range(n)) for n in range(1,65)).encode()
  guards={"ip":"ValueError: aiodns requires canonical IPv4","empty":"ValueError: aiodns fixture requires 1..64 A records","ttl":"ValueError: aiodns TTL requires unsigned 32-bit integer","name":"ValueError: aiodns fixture hostname must be bounded and end in .invalid","close":"RuntimeError: aiodns fake channel requires one query then close","twice":"RuntimeError: aiodns fake channel accepts one query"}
  for flags in ([],['-O']):
   comp=run([rustc,'--edition=2021','-Awarnings',*flags,direct,'-o',bin],d);assert comp.returncode==0,comp.stderr
   actual=run([bin],d,env);assert actual.returncode==0 and actual.stderr==b'' and actual.stdout==expected,actual
   for mode,msg in guards.items():
    actual=run([bin,mode],d,env);assert actual.returncode==1 and actual.stderr==(msg+'\n').encode() and actual.stdout==b'',actual
  print(f'{len(fixtures)} local aiodns workflows, {2*len(fixtures)} actual debug/opt binaries, {len(out.splitlines())} stdout projections, {len(out)} bytes, SHA256 {sha(out)}, {len(BAD)*3} atomics, {members} pinned members')
  print(f'Native local future: 64 sizes / 2080 records per mode, 6 guards per mode, SHA256 {sha(expected)}')
if __name__=='__main__':main()
