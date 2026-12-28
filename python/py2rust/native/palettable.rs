/*
Apache-Style Software License for ColorBrewer software and ColorBrewer Color Schemes

Copyright (c) 2002 Cynthia Brewer, Mark Harrower, and The Pennsylvania State University.

Licensed under the Apache License, Version 2.0 (the "License"); you may not use this file except in compliance with the License.
You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and limitations under the License.


Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
1. Redistributions as source code must retain the above copyright notice, this list of conditions and the following disclaimer.
2. The end-user documentation included with the redistribution, if any, must include the following acknowledgment:
This product includes color specifications and designs developed by Cynthia Brewer (http://colorbrewer.org/).
Alternately, this acknowledgment may appear in the software itself, if and wherever such third-party acknowledgments normally appear.
4. The name "ColorBrewer" must not be used to endorse or promote products derived from this software without prior written permission.
For written permission, please contact Cynthia Brewer at cbrewer@psu.edu.
5. Products derived from this software may not be called "ColorBrewer", nor may "ColorBrewer" appear in their name, without prior written permission of Cynthia Brewer.
*/
// Independent bounded native projection of nine versioned RGB API values.
// This product includes color specifications and designs developed by Cynthia Brewer (http://colorbrewer.org/).
use super::py_rt::{fail,Pos};
#[derive(Clone,Copy)]
pub struct Palette([[u8;3];3]);
#[derive(Clone,Copy)]
pub struct Row([u8;3]);
fn index(v:i128,pos:Pos)->usize{
 let n=if v<0 {v+3} else {v};
 if !(0..3).contains(&n){fail(pos,"IndexError: list index out of range");}
 n as usize
}
impl Palette{
 pub fn set1_3()->Self{Self([[228,26,28],[55,126,184],[77,175,74]])}
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn at(&self,i:i128,pos:Pos)->Row{Row(self.0[index(i,pos)])}
 pub fn text(&self)->String{
  format!("[{}]",self.0.iter().map(|&r|Row(r).text()).collect::<Vec<_>>().join(", "))
 }
}
impl Row{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn at(&self,i:i128,pos:Pos)->i128{self.0[index(i,pos)] as i128}
 pub fn text(&self)->String{
  format!("[{}]",self.0.iter().map(|v|v.to_string()).collect::<Vec<_>>().join(", "))
 }
}
