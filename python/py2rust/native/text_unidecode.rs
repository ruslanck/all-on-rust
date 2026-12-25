// Independently authored conservative conventional Russian transliteration.
// This is an explicit subset, not the text-unidecode data tables/code.  The
// separately pinned text-unidecode 1.3 package is a test oracle only.
use super::py_rt::{fail, Pos};

fn russian_letter(c: char) -> Option<&'static str> {
    // Unambiguous familiar Roman equivalents and conventional digraphs.
    Some(match c {
        'а' => "a",  'А' => "A",
        'б' => "b",  'Б' => "B",
        'в' => "v",  'В' => "V",
        'г' => "g",  'Г' => "G",
        'д' => "d",  'Д' => "D",
        'е' => "e",  'Е' => "E",
        'ж' => "zh", 'Ж' => "Zh",
        'з' => "z",  'З' => "Z",
        'и' => "i",  'И' => "I",
        'к' => "k",  'К' => "K",
        'л' => "l",  'Л' => "L",
        'м' => "m",  'М' => "M",
        'н' => "n",  'Н' => "N",
        'о' => "o",  'О' => "O",
        'п' => "p",  'П' => "P",
        'р' => "r",  'Р' => "R",
        'с' => "s",  'С' => "S",
        'т' => "t",  'Т' => "T",
        'у' => "u",  'У' => "U",
        'ф' => "f",  'Ф' => "F",
        'х' => "kh", 'Х' => "Kh",
        'ц' => "ts", 'Ц' => "Ts",
        'ч' => "ch", 'Ч' => "Ch",
        'ш' => "sh", 'Ш' => "Sh",
        'щ' => "shch", 'Щ' => "Shch",
        'ы' => "y",  'Ы' => "Y",
        'э' => "e",  'Э' => "E",
        _ => return None,
    })
}

pub fn unidecode(data: String, pos: Pos) -> String {
    if data.len() > 4096 {
        fail(pos, "ValueError: outside supported text_unidecode text subset");
    }
    let mut out = String::new();
    for c in data.chars() {
        if c.is_ascii() {
            out.push(c);
        } else if let Some(roman) = russian_letter(c) {
            out.push_str(roman);
        } else {
            fail(pos, "ValueError: outside supported text_unidecode text subset");
        }
    }
    out
}
