// Included inside py_rt only for active jsonpatch 1.49 code. This child
// module has access to IntList's private shared Vec; no change to earlier
// generated runtimes when jsonpatch is unused.
pub mod py_jsonpatch {
    use super::{fail, IntList, Pos};

    const ARRAY_CAP: usize = 4096;
    #[derive(Clone, Copy)]
    pub enum ArrayOp<'a> {
        Add(&'a str, i128),
        Remove(&'a str),
        Replace(&'a str, i128),
    }

    fn index(path: &str, pos: Pos) -> usize {
        path.strip_prefix('/').and_then(|s|s.parse::<usize>().ok())
            .unwrap_or_else(||fail(pos,"jsonpatch invalid supported array path"))
    }

    pub fn array(doc: IntList, patch: &[ArrayOp<'_>], in_place: bool, pos: Pos) -> IntList {
        let out = if in_place { doc } else { doc.shallow_copy() };
        {
            let mut list = out.0.borrow_mut();
            if list.len() > ARRAY_CAP { fail(pos, "jsonpatch list exceeds 4096 elements"); }
            for op in patch {
                match *op {
                    ArrayOp::Add(path, v) => {
                        let i = if path == "/-" { list.len() } else { index(path,pos) };
                        if i > list.len() { fail(pos,"JsonPatchConflict: can't insert outside of list"); }
                        if list.len() == ARRAY_CAP { fail(pos,"jsonpatch list exceeds 4096 elements"); }
                        list.insert(i,v);
                    }
                    ArrayOp::Remove(path) => {
                        let i=index(path,pos);
                        if i>=list.len() { fail(pos,&format!("JsonPatchPathNotFound: can't remove a non-existent object '{i}'")); }
                        list.remove(i);
                    }
                    ArrayOp::Replace(path,v) => {
                        let i=index(path,pos);
                        if i>=list.len() { fail(pos,"JsonPatchPathNotFound: can't replace outside of list"); }
                        list[i]=v;
                    }
                }
            }
        }
        out
    }

    #[derive(Clone, Copy)]
    pub enum Scalar<'a> { Int(i128), Bool(bool), Text(&'a str), Null }
    #[derive(Clone, Copy)]
    pub enum ObjectOp<'a> { Add(&'a str,Scalar<'a>), Remove(&'a str), Replace(&'a str,Scalar<'a>) }

    pub struct Object<'a>(Vec<(String,Scalar<'a>)>);
    impl<'a> Object<'a> {
        pub fn len(&self)->i128 { self.0.len() as i128 }
        fn get(&self,key:&str,pos:Pos)->Scalar<'a> {
            self.0.iter().find(|(k,_)|k==key).map(|(_,v)|*v)
                .unwrap_or_else(||fail(pos,"jsonpatch missing projected field"))
        }
        pub fn int_at(&self,key:&str,pos:Pos)->i128 {
            match self.get(key,pos) {Scalar::Int(n)=>n,_=>fail(pos,"jsonpatch projected field is not int")}
        }
        pub fn bool_at(&self,key:&str,pos:Pos)->bool {
            match self.get(key,pos) {Scalar::Bool(n)=>n,_=>fail(pos,"jsonpatch projected field is not bool")}
        }
        pub fn str_at(&self,key:&str,pos:Pos)->String {
            match self.get(key,pos) {Scalar::Text(n)=>n.to_owned(),_=>fail(pos,"jsonpatch projected field is not str")}
        }
        pub fn null_at(&self,key:&str,pos:Pos) {
            match self.get(key,pos) {Scalar::Null=>(),_=>fail(pos,"jsonpatch projected field is not null")}
        }
    }

    fn key(path:&str,pos:Pos)->String {
        let mut s=path.strip_prefix('/').unwrap_or_else(||fail(pos,"jsonpatch invalid object path")).chars();
        let mut out=String::new();
        while let Some(c)=s.next() {
            match c {
                '~' => match s.next() {Some('0')=>out.push('~'),Some('1')=>out.push('/'),_=>fail(pos,"jsonpatch invalid object escape")},
                '/' => fail(pos,"jsonpatch nested paths unsupported"),
                _ => out.push(c),
            }
        }
        out
    }

    pub fn object<'a>(doc:&[(&str,Scalar<'a>)],patch:&[ObjectOp<'a>],_in_place:bool,pos:Pos)->Object<'a> {
        // The literal document is fresh and unaliased in this admitted form.
        let mut fields:Vec<_>=doc.iter().map(|(k,v)|(k.to_string(),*v)).collect();
        for op in patch {
            match *op {
                ObjectOp::Add(path,v) => {
                    let k=key(path,pos);
                    if let Some((_,old))=fields.iter_mut().find(|(old,_)|*old==k) { *old=v; }
                    else { if fields.len()>=64 { fail(pos,"jsonpatch object exceeds 64 fields"); } fields.push((k,v)); }
                }
                ObjectOp::Remove(path) => {
                    let k=key(path,pos);
                    let i=fields.iter().position(|(old,_)|*old==k).unwrap_or_else(||fail(pos,"jsonpatch remove missing field"));
                    fields.remove(i);
                }
                ObjectOp::Replace(path,v) => {
                    let k=key(path,pos);
                    let (_,old)=fields.iter_mut().find(|(old,_)|*old==k).unwrap_or_else(||fail(pos,"jsonpatch replace missing field"));
                    *old=v;
                }
            }
        }
        Object(fields)
    }
}
