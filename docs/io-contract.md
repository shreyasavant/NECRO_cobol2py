# Supported COBOL execution and I/O contract

NECRO executes real GnuCOBOL binaries, so a program must be driveable one record at a time and comparable byte for byte. Uploaded programs (`POST /api/programs`, or the Upload control in the Resurrection Chamber) are checked against this contract by `backend/necro/analysis/cobol.py` and then compiled inside the sandbox. A violation returns HTTP 422 with the clause that failed.

## Program shape
- Fixed-format source, at most 64 KiB, no NUL bytes. Comment lines start with `*` or `*>`.
- Input: `SELECT IN-FILE ASSIGN TO KEYBOARD ORGANIZATION IS LINE SEQUENTIAL`, with `01 IN-REC` under the FD. One record per stdin line, read until EOF.
- Output: `01 OUT-REC` in WORKING-STORAGE, written with `DISPLAY OUT-REC` exactly once per input record.
- `IN-REC` and `OUT-REC` contain flat elementary `05` items (no nested groups, REDEFINES, OCCURS).

## Field types
| COBOL | Wire format |
|---|---|
| `PIC X(n)` / `A(n)` | n characters, space padded |
| `PIC 9(i)V9(f)` | i+f digits, implied decimal point |
| `PIC S9(i)V9(f) SIGN LEADING SEPARATE` | `+`/`-` then i+f digits |
| `... SIGN TRAILING SEPARATE` | i+f digits then `+`/`-` |

Signed fields without `SEPARATE` are rejected because overpunched signs are not portable across compilers.

## Modern side
A Python module defining `process(req: dict) -> dict` for one record. Request keys are the COBOL field names with `IN-` removed, lower-cased, `-` to `_` (`IN-BAL` -> `bal`). Numeric fields arrive as `decimal.Decimal`. A numeric field whose bytes are not valid digits arrives as a `str` and must be rejected the way COBOL `IS NOT NUMERIC` does. The response must contain every `OUT-REC` field; values are re-encoded to the fixed-width layout and compared byte for byte with the COBOL output. A value that does not fit its PIC is a mismatch.

## Not supported
File I/O beyond stdin/stdout, CALL, SORT, tables (OCCURS), REDEFINES, floating-point (COMP-1/2), packed/binary USAGE for the record layouts, cross-record state. Static rule extraction covers IF, EVALUATE/WHEN, COMPUTE and MOVE; other statements run correctly (they are executed, not interpreted) but contribute no extracted rules or boundary literals.
