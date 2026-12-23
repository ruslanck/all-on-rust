// Immutable CPython 3.12.16 dis.opname metadata. No disassembly or execution.
use super::py_rt::{fail, Pos};

const OPNAME: [&str; 267] = [
    "CACHE", "POP_TOP", "PUSH_NULL", "INTERPRETER_EXIT", "END_FOR",
    "END_SEND", "<6>", "<7>", "<8>", "NOP",
    "<10>", "UNARY_NEGATIVE", "UNARY_NOT", "<13>", "<14>",
    "UNARY_INVERT", "<16>", "RESERVED", "<18>", "<19>",
    "<20>", "<21>", "<22>", "<23>", "<24>",
    "BINARY_SUBSCR", "BINARY_SLICE", "STORE_SLICE", "<28>", "<29>",
    "GET_LEN", "MATCH_MAPPING", "MATCH_SEQUENCE", "MATCH_KEYS", "<34>",
    "PUSH_EXC_INFO", "CHECK_EXC_MATCH", "CHECK_EG_MATCH", "<38>", "<39>",
    "<40>", "<41>", "<42>", "<43>", "<44>",
    "<45>", "<46>", "<47>", "<48>", "WITH_EXCEPT_START",
    "GET_AITER", "GET_ANEXT", "BEFORE_ASYNC_WITH", "BEFORE_WITH", "END_ASYNC_FOR",
    "CLEANUP_THROW", "<56>", "<57>", "<58>", "<59>",
    "STORE_SUBSCR", "DELETE_SUBSCR", "<62>", "<63>", "<64>",
    "<65>", "<66>", "<67>", "GET_ITER", "GET_YIELD_FROM_ITER",
    "<70>", "LOAD_BUILD_CLASS", "<72>", "<73>", "LOAD_ASSERTION_ERROR",
    "RETURN_GENERATOR", "<76>", "<77>", "<78>", "<79>",
    "<80>", "<81>", "<82>", "RETURN_VALUE", "<84>",
    "SETUP_ANNOTATIONS", "<86>", "LOAD_LOCALS", "<88>", "POP_EXCEPT",
    "STORE_NAME", "DELETE_NAME", "UNPACK_SEQUENCE", "FOR_ITER", "UNPACK_EX",
    "STORE_ATTR", "DELETE_ATTR", "STORE_GLOBAL", "DELETE_GLOBAL", "SWAP",
    "LOAD_CONST", "LOAD_NAME", "BUILD_TUPLE", "BUILD_LIST", "BUILD_SET",
    "BUILD_MAP", "LOAD_ATTR", "COMPARE_OP", "IMPORT_NAME", "IMPORT_FROM",
    "JUMP_FORWARD", "<111>", "<112>", "<113>", "POP_JUMP_IF_FALSE",
    "POP_JUMP_IF_TRUE", "LOAD_GLOBAL", "IS_OP", "CONTAINS_OP", "RERAISE",
    "COPY", "RETURN_CONST", "BINARY_OP", "SEND", "LOAD_FAST",
    "STORE_FAST", "DELETE_FAST", "LOAD_FAST_CHECK", "POP_JUMP_IF_NOT_NONE", "POP_JUMP_IF_NONE",
    "RAISE_VARARGS", "GET_AWAITABLE", "MAKE_FUNCTION", "BUILD_SLICE", "JUMP_BACKWARD_NO_INTERRUPT",
    "MAKE_CELL", "LOAD_CLOSURE", "LOAD_DEREF", "STORE_DEREF", "DELETE_DEREF",
    "JUMP_BACKWARD", "LOAD_SUPER_ATTR", "CALL_FUNCTION_EX", "LOAD_FAST_AND_CLEAR", "EXTENDED_ARG",
    "LIST_APPEND", "SET_ADD", "MAP_ADD", "<148>", "COPY_FREE_VARS",
    "YIELD_VALUE", "RESUME", "MATCH_CLASS", "<153>", "<154>",
    "FORMAT_VALUE", "BUILD_CONST_KEY_MAP", "BUILD_STRING", "<158>", "<159>",
    "<160>", "<161>", "LIST_EXTEND", "SET_UPDATE", "DICT_MERGE",
    "DICT_UPDATE", "<166>", "<167>", "<168>", "<169>",
    "<170>", "CALL", "KW_NAMES", "CALL_INTRINSIC_1", "CALL_INTRINSIC_2",
    "LOAD_FROM_DICT_OR_GLOBALS", "LOAD_FROM_DICT_OR_DEREF", "<177>", "<178>", "<179>",
    "<180>", "<181>", "<182>", "<183>", "<184>",
    "<185>", "<186>", "<187>", "<188>", "<189>",
    "<190>", "<191>", "<192>", "<193>", "<194>",
    "<195>", "<196>", "<197>", "<198>", "<199>",
    "<200>", "<201>", "<202>", "<203>", "<204>",
    "<205>", "<206>", "<207>", "<208>", "<209>",
    "<210>", "<211>", "<212>", "<213>", "<214>",
    "<215>", "<216>", "<217>", "<218>", "<219>",
    "<220>", "<221>", "<222>", "<223>", "<224>",
    "<225>", "<226>", "<227>", "<228>", "<229>",
    "<230>", "<231>", "<232>", "<233>", "<234>",
    "<235>", "<236>", "INSTRUMENTED_LOAD_SUPER_ATTR", "INSTRUMENTED_POP_JUMP_IF_NONE", "INSTRUMENTED_POP_JUMP_IF_NOT_NONE",
    "INSTRUMENTED_RESUME", "INSTRUMENTED_CALL", "INSTRUMENTED_RETURN_VALUE", "INSTRUMENTED_YIELD_VALUE", "INSTRUMENTED_CALL_FUNCTION_EX",
    "INSTRUMENTED_JUMP_FORWARD", "INSTRUMENTED_JUMP_BACKWARD", "INSTRUMENTED_RETURN_CONST", "INSTRUMENTED_FOR_ITER", "INSTRUMENTED_POP_JUMP_IF_FALSE",
    "INSTRUMENTED_POP_JUMP_IF_TRUE", "INSTRUMENTED_END_FOR", "INSTRUMENTED_END_SEND", "INSTRUMENTED_INSTRUCTION", "INSTRUMENTED_LINE",
    "<255>", "SETUP_FINALLY", "SETUP_CLEANUP", "SETUP_WITH", "POP_BLOCK",
    "JUMP", "JUMP_NO_INTERRUPT", "LOAD_METHOD", "LOAD_SUPER_METHOD", "LOAD_ZERO_SUPER_METHOD",
    "LOAD_ZERO_SUPER_ATTR", "STORE_FAST_MAYBE_NULL",
];

pub fn opname(index: i128, pos: Pos) -> String {
    if isize::try_from(index).is_err() {
        fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
    }
    let n = OPNAME.len() as i128;
    let adjusted = if index < 0 { index + n } else { index };
    if !(0..n).contains(&adjusted) {
        fail(pos, "IndexError: list index out of range");
    }
    OPNAME[adjusted as usize].to_owned()
}
