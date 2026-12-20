// Default excel dialect only. Each input string ends a *physical line*, but that
// boundary is not itself a character: inside a quoted field it adds no newline.
use super::py_rt::{fail, Pos};
use std::rc::Rc;

#[derive(Clone, PartialEq)]
pub struct Row(Rc<[String]>);

impl Row {
    pub fn len(&self) -> i128 { self.0.len() as i128 }

    pub fn at(&self, index: i128, pos: Pos) -> String {
        if isize::try_from(index).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        let index = if index < 0 { self.len() + index } else { index };
        if !(0..self.len()).contains(&index) { fail(pos, "IndexError: list index out of range"); }
        self.0[index as usize].clone()
    }

    pub fn cells(self) -> impl Iterator<Item=String> {
        (0..self.0.len()).map(move |i| self.0[i].clone())
    }
}

pub struct Reader {
    lines: std::vec::IntoIter<String>,
    pos: Pos,
}

#[derive(PartialEq, Eq)]
enum State { Start, Bare, Quoted, Closed, Ended }

const LIMIT: usize = 131_072;  // CPython's default, in Unicode code points.
const TOO_LONG: &str = "_csv.Error: field larger than field limit (131072)";
const EXTRA: &str =
    "_csv.Error: new-line character seen in unquoted field - do you need to open the file with newline=''?";

impl Reader {
    pub fn new(lines: Vec<String>, pos: Pos) -> Self {
        Self { lines: lines.into_iter(), pos }
    }

    // Consume only one logical record so that break/return does not parse a
    // later malformed line. A display's expressions have already run in order.
    pub(super) fn try_row(&mut self) -> Result<Option<Row>, &'static str> {
        use self::State::*;
        let mut fields = Vec::new();
        let mut field = String::new();
        let mut length = 0;
        let mut state = Start;
        for line in self.lines.by_ref() {
            for c in line.chars() {
                match (c, &state) {
                    ('\r' | '\n', Ended) => continue,
                    (_, Ended) => return Err(EXTRA),
                    ('"', Start) => { state = Quoted; continue; }
                    ('"', Quoted) => { state = Closed; continue; }
                    ('"', Closed) => { state = Quoted; }  // a doubled quote is data
                    (_, Quoted) => {}  // includes commas and physical CR/LF
                    (',', _) => {
                        fields.push(std::mem::take(&mut field));
                        length = 0;
                        state = Start;
                        continue;
                    }
                    ('\r' | '\n', _) => {
                        if state != Start || !fields.is_empty() {
                            fields.push(std::mem::take(&mut field));
                        }
                        state = Ended;
                        continue;
                    }
                    (_, _) => { state = Bare; }  // includes text after a closing quote (non-strict)
                }
                if length == LIMIT { return Err(TOO_LONG); }
                length += 1;
                field.push(c);
            }
            if state == Quoted { continue; }
            if state != Ended && (state != Start || !fields.is_empty()) {
                fields.push(field);
            }
            return Ok(Some(Row(fields.into())));
        }
        if state == Quoted {
            // Non-strict EOF accepts even an empty, unterminated quoted field.
            fields.push(field);
            Ok(Some(Row(fields.into())))
        } else {
            Ok(None)
        }
    }
}

impl Iterator for Reader {
    type Item = Row;
    fn next(&mut self) -> Option<Row> {
        self.try_row().unwrap_or_else(|message| fail(self.pos, message))
    }
}
