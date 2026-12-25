// Native bounded emoji 2.16.0 English shortcodes; only selected factual names.
// Names verified against the BSD-licensed emoji 2.16.0 English lookup data.
// Unicode data origin: emoji-test.txt and emoji-variation-sequences.txt; see UNICODE-LICENSE.txt.
// Upstream BSD license follows, retained in generated source.
// New BSD License
// 
// Copyright (c) 2014-2026, Taehoon Kim, Kevin Wurster
// All rights reserved.
// 
// Redistribution and use in source and binary forms, with or without
// modification, are permitted provided that the following conditions are met:
// 
// * Redistributions of source code must retain the above copyright notice, this
//   list of conditions and the following disclaimer.
// 
// * Redistributions in binary form must reproduce the above copyright notice,
//   this list of conditions and the following disclaimer in the documentation
//   and/or other materials provided with the distribution.
// 
// * The names of its contributors may not be used to endorse or promote products
//   derived from this software without specific prior written permission.
// 
// THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
// AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
// IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
// DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
// FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
// DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
// SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
// CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
// OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
// OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
// Unicode data license (as distributed with this project):
// UNICODE, INC. LICENSE AGREEMENT - DATA FILES AND SOFTWARE
// 
// See Terms of Use <https://www.unicode.org/copyright.html>
// for definitions of Unicode Inc.’s Data Files and Software.
// 
// NOTICE TO USER: Carefully read the following legal agreement.
// BY DOWNLOADING, INSTALLING, COPYING OR OTHERWISE USING UNICODE INC.'S
// DATA FILES ("DATA FILES"), AND/OR SOFTWARE ("SOFTWARE"),
// YOU UNEQUIVOCALLY ACCEPT, AND AGREE TO BE BOUND BY, ALL OF THE
// TERMS AND CONDITIONS OF THIS AGREEMENT.
// IF YOU DO NOT AGREE, DO NOT DOWNLOAD, INSTALL, COPY, DISTRIBUTE OR USE
// THE DATA FILES OR SOFTWARE.
// 
// COPYRIGHT AND PERMISSION NOTICE
// 
// Copyright © 1991-2022 Unicode, Inc. All rights reserved.
// Distributed under the Terms of Use in https://www.unicode.org/copyright.html.
// 
// Permission is hereby granted, free of charge, to any person obtaining
// a copy of the Unicode data files and any associated documentation
// (the "Data Files") or Unicode software and any associated documentation
// (the "Software") to deal in the Data Files or Software
// without restriction, including without limitation the rights to use,
// copy, modify, merge, publish, distribute, and/or sell copies of
// the Data Files or Software, and to permit persons to whom the Data Files
// or Software are furnished to do so, provided that either
// (a) this copyright and permission notice appear with all copies
// of the Data Files or Software, or
// (b) this copyright and permission notice appear in associated
// Documentation.
// 
// THE DATA FILES AND SOFTWARE ARE PROVIDED "AS IS", WITHOUT WARRANTY OF
// ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
// WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
// NONINFRINGEMENT OF THIRD PARTY RIGHTS.
// IN NO EVENT SHALL THE COPYRIGHT HOLDER OR HOLDERS INCLUDED IN THIS
// NOTICE BE LIABLE FOR ANY CLAIM, OR ANY SPECIAL INDIRECT OR CONSEQUENTIAL
// DAMAGES, OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE,
// DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER
// TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR
// PERFORMANCE OF THE DATA FILES OR SOFTWARE.
// 
// Except as contained in this notice, the name of a copyright holder
// shall not be used in advertising or otherwise to promote the sale,
// use or other dealings in these Data Files or Software without prior
// written authorization of the copyright holder.
use super::py_rt::{fail, Pos};

// Sort longest first, ensuring exact longest-match over selected sequences.
const TOKENS: &[(&str, &str)] = &[
    ("\u{23}\u{fe0f}\u{20e3}", ":keycap_#:"),
    ("\u{2a}\u{fe0f}\u{20e3}", ":keycap_*:"),
    ("\u{30}\u{fe0f}\u{20e3}", ":keycap_0:"),
    ("\u{31}\u{fe0f}\u{20e3}", ":keycap_1:"),
    ("\u{32}\u{fe0f}\u{20e3}", ":keycap_2:"),
    ("\u{33}\u{fe0f}\u{20e3}", ":keycap_3:"),
    ("\u{34}\u{fe0f}\u{20e3}", ":keycap_4:"),
    ("\u{35}\u{fe0f}\u{20e3}", ":keycap_5:"),
    ("\u{36}\u{fe0f}\u{20e3}", ":keycap_6:"),
    ("\u{37}\u{fe0f}\u{20e3}", ":keycap_7:"),
    ("\u{38}\u{fe0f}\u{20e3}", ":keycap_8:"),
    ("\u{39}\u{fe0f}\u{20e3}", ":keycap_9:"),
    ("\u{1f468}\u{200d}\u{1f4bb}", ":man_technologist:"),
    ("\u{1f469}\u{200d}\u{1f4bb}", ":woman_technologist:"),
    ("\u{1f9d1}\u{200d}\u{1f4bb}", ":technologist:"),
    ("\u{23}\u{20e3}", ":keycap_#:"),
    ("\u{2a}\u{20e3}", ":keycap_*:"),
    ("\u{30}\u{20e3}", ":keycap_0:"),
    ("\u{31}\u{20e3}", ":keycap_1:"),
    ("\u{32}\u{20e3}", ":keycap_2:"),
    ("\u{33}\u{20e3}", ":keycap_3:"),
    ("\u{34}\u{20e3}", ":keycap_4:"),
    ("\u{35}\u{20e3}", ":keycap_5:"),
    ("\u{36}\u{20e3}", ":keycap_6:"),
    ("\u{37}\u{20e3}", ":keycap_7:"),
    ("\u{38}\u{20e3}", ":keycap_8:"),
    ("\u{39}\u{20e3}", ":keycap_9:"),
    ("\u{2665}\u{fe0f}", ":heart_suit:"),
    ("\u{26a0}\u{fe0f}", ":warning:"),
    ("\u{2764}\u{fe0f}", ":red_heart:"),
    ("\u{1f1e8}\u{1f1f3}", ":China:"),
    ("\u{1f1e9}\u{1f1ea}", ":Germany:"),
    ("\u{1f1f7}\u{1f1fa}", ":Russia:"),
    ("\u{1f1fa}\u{1f1f8}", ":United_States:"),
    ("\u{1f44d}\u{1f3fb}", ":thumbs_up_light_skin_tone:"),
    ("\u{1f44d}\u{1f3fc}", ":thumbs_up_medium-light_skin_tone:"),
    ("\u{1f44d}\u{1f3fd}", ":thumbs_up_medium_skin_tone:"),
    ("\u{1f44d}\u{1f3fe}", ":thumbs_up_medium-dark_skin_tone:"),
    ("\u{1f44d}\u{1f3ff}", ":thumbs_up_dark_skin_tone:"),
    ("\u{2615}", ":hot_beverage:"),
    ("\u{2665}", ":heart_suit:"),
    ("\u{26a0}", ":warning:"),
    ("\u{2705}", ":check_mark_button:"),
    ("\u{274c}", ":cross_mark:"),
    ("\u{2764}", ":red_heart:"),
    ("\u{2b50}", ":star:"),
    ("\u{1f34e}", ":red_apple:"),
    ("\u{1f355}", ":pizza:"),
    ("\u{1f389}", ":party_popper:"),
    ("\u{1f40d}", ":snake:"),
    ("\u{1f431}", ":cat_face:"),
    ("\u{1f436}", ":dog_face:"),
    ("\u{1f44b}", ":waving_hand:"),
    ("\u{1f44d}", ":thumbs_up:"),
    ("\u{1f44e}", ":thumbs_down:"),
    ("\u{1f44f}", ":clapping_hands:"),
    ("\u{1f468}", ":man:"),
    ("\u{1f469}", ":woman:"),
    ("\u{1f4a1}", ":light_bulb:"),
    ("\u{1f4aa}", ":flexed_biceps:"),
    ("\u{1f4bb}", ":laptop:"),
    ("\u{1f525}", ":fire:"),
    ("\u{1f600}", ":grinning_face:"),
    ("\u{1f601}", ":beaming_face_with_smiling_eyes:"),
    ("\u{1f602}", ":face_with_tears_of_joy:"),
    ("\u{1f603}", ":grinning_face_with_big_eyes:"),
    ("\u{1f604}", ":grinning_face_with_smiling_eyes:"),
    ("\u{1f605}", ":grinning_face_with_sweat:"),
    ("\u{1f606}", ":grinning_squinting_face:"),
    ("\u{1f609}", ":winking_face:"),
    ("\u{1f60a}", ":smiling_face_with_smiling_eyes:"),
    ("\u{1f60d}", ":smiling_face_with_heart-eyes:"),
    ("\u{1f60e}", ":smiling_face_with_sunglasses:"),
    ("\u{1f618}", ":face_blowing_a_kiss:"),
    ("\u{1f621}", ":enraged_face:"),
    ("\u{1f622}", ":crying_face:"),
    ("\u{1f62d}", ":loudly_crying_face:"),
    ("\u{1f634}", ":sleeping_face:"),
    ("\u{1f642}", ":slightly_smiling_face:"),
    ("\u{1f643}", ":upside-down_face:"),
    ("\u{1f64f}", ":folded_hands:"),
    ("\u{1f680}", ":rocket:"),
    ("\u{1f914}", ":thinking_face:"),
    ("\u{1f923}", ":rolling_on_the_floor_laughing:"),
    ("\u{1f970}", ":smiling_face_with_hearts:"),
    ("\u{1f9d1}", ":person:"),
];

pub fn demojize(data: String, pos: Pos) -> String {
    if data.len() > 4096 {
        fail(pos, "ValueError: outside supported emoji text subset");
    }
    let mut remaining = data.as_str();
    let mut out = String::new();
    while !remaining.is_empty() {
        if let Some((token, name)) = TOKENS.iter().find(|(token, _)| remaining.starts_with(token)) {
            out.push_str(name);
            remaining = &remaining[token.len()..];
        } else {
            let ch = remaining.chars().next().unwrap();
            if !(ch.is_ascii() || matches!(ch, '\u{401}' | '\u{410}'..='\u{44f}' | '\u{451}')) {
                fail(pos, "ValueError: outside supported emoji text subset");
            }
            out.push(ch);
            remaining = &remaining[ch.len_utf8()..];
        }
    }
    out
}
