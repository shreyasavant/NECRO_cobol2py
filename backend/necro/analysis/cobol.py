"""Deterministic COBOL analysis (the Archaeologist's non-LLM foundation).

Supported subset, documented in docs/io-contract.md:
  * fixed-format source, `*>` and `*` comment lines
  * a record group named IN-REC (program input) and OUT-REC (program output)
  * PIC clauses made of X/A/9/S/V with repeat counts; signed numerics must use
    SIGN LEADING|TRAILING SEPARATE (explicit sign character)
  * 88-level condition names, VALUE literals
  * IF / EVALUATE-WHEN / COMPUTE / MOVE statements are indexed for rule
    extraction; literals compared against fields seed boundary-value tests.

Everything here is deterministic static analysis. Nothing is executed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


class CobolContractError(ValueError):
    """Program does not satisfy NECRO's supported I/O contract."""


@dataclass
class Field:
    name: str
    kind: str  # "alnum" | "numeric"
    offset: int
    length: int
    digits: int = 0  # total digits for numeric
    scale: int = 0
    signed: bool = False
    sign_position: str = ""  # "leading" | "trailing"
    pic: str = ""
    line: int = 0
    conditions: list[str] = field(default_factory=list)  # 88-level literal values

    @property
    def int_digits(self) -> int:
        return self.digits - self.scale

    @property
    def max_value(self) -> Decimal:
        return Decimal(10) ** self.int_digits - Decimal(1).scaleb(-self.scale)

    @property
    def unit(self) -> Decimal:
        return Decimal(1).scaleb(-self.scale)

    def to_json(self) -> dict[str, Any]:
        return {
            "name": self.name, "kind": self.kind, "offset": self.offset,
            "length": self.length, "digits": self.digits, "scale": self.scale,
            "signed": self.signed, "pic": self.pic, "line": self.line,
            "max": str(self.max_value) if self.kind == "numeric" else None,
            "values": self.conditions,
        }


@dataclass
class Layout:
    group: str
    fields: list[Field]

    @property
    def width(self) -> int:
        return sum(f.length for f in self.fields)

    def by_name(self, n: str) -> Field:
        for f in self.fields:
            if f.name == n:
                return f
        raise KeyError(n)

    def encode(self, values: dict[str, Any]) -> str:
        out = []
        for f in self.fields:
            v = values[f.name]
            if f.kind == "alnum":
                s = str(v)
                if len(s) > f.length:
                    raise ValueError(f"{f.name}: value too long")
                out.append(s.ljust(f.length))
            else:
                if isinstance(v, RawText):
                    out.append(str(v).ljust(f.length)[: f.length])
                    continue
                d = Decimal(str(v))
                if d != d.quantize(f.unit):
                    raise ValueError(f"{f.name}: scale exceeds {f.scale}")
                if d < 0 and not f.signed:
                    raise ValueError(f"{f.name}: negative in unsigned field")
                digits = str(int(abs(d).scaleb(f.scale))).rjust(f.digits, "0")
                if len(digits) > f.digits:
                    raise ValueError(f"{f.name}: value too large")
                sign = ("-" if d < 0 else "+") if f.signed else ""
                out.append(sign + digits if f.sign_position != "trailing" else digits + sign)
        return "".join(out)

    def decode(self, line: str) -> dict[str, Any]:
        if len(line) != self.width:
            raise ValueError(f"{self.group}: expected {self.width} chars, got {len(line)}: {line!r}")
        res: dict[str, Any] = {}
        for f in self.fields:
            raw = line[f.offset: f.offset + f.length]
            if f.kind == "alnum":
                res[f.name] = raw.rstrip()
            else:
                try:
                    sign = 1
                    body = raw
                    if f.signed:
                        if f.sign_position == "trailing":
                            sign = -1 if raw[-1] == "-" else 1
                            body = raw[:-1]
                        else:
                            sign = -1 if raw[0] == "-" else 1
                            body = raw[1:]
                    if not body.isdigit():
                        raise ValueError
                    res[f.name] = (Decimal(int(body)).scaleb(-f.scale)) * sign
                except ValueError:
                    res[f.name] = RawText(raw)
        return res


class RawText(str):
    """A numeric field whose bytes are not a valid number (used for invalid-input tests)."""


# ---------------------------------------------------------------- parsing

_PIC_RE = re.compile(r"\bPIC(?:TURE)?\s+(?:IS\s+)?([A-Z0-9()VS.]+)", re.I)


def _expand_pic(pic: str) -> str:
    return re.sub(r"(.)\((\d+)\)", lambda m: m.group(1) * int(m.group(2)), pic.upper())


def clean_source(src: str) -> list[tuple[int, str]]:
    """Return (line_no, text) for non-comment lines, columns 8-72 of fixed format."""
    out = []
    for i, raw in enumerate(src.splitlines(), 1):
        if len(raw) > 6 and raw[6] in "*/":
            continue
        text = raw[6:72] if len(raw) > 6 else ""
        if raw.strip().startswith("*>"):
            continue
        text = re.sub(r"\*>.*$", "", text).rstrip()
        if text.strip():
            out.append((i, text))
    return out


@dataclass
class DataItem:
    level: int
    name: str
    pic: str
    sign_sep: str  # "", "leading", "trailing"
    value: str | None
    line: int
    parent: str | None


def _parse_data(lines: list[tuple[int, str]]) -> list[DataItem]:
    """Parse statements ending with '.' in the DATA DIVISION."""
    text_lines = []
    in_data = False
    for ln, t in lines:
        up = t.upper().strip()
        if up.startswith("DATA DIVISION"):
            in_data = True
            continue
        if up.startswith("PROCEDURE DIVISION"):
            break
        if in_data:
            text_lines.append((ln, t))
    # join into sentences
    items: list[DataItem] = []
    buf, start = "", 0
    sentences = []
    for ln, t in text_lines:
        if not buf:
            start = ln
        buf += " " + t.strip()
        if buf.rstrip().endswith("."):
            sentences.append((start, buf.strip()))
            buf = ""
    stack: list[tuple[int, str]] = []
    for ln, s in sentences:
        m = re.match(r"(\d\d)\s+([A-Z0-9-]+)?(.*)\.$", s, re.I)
        if not m:
            continue
        level = int(m.group(1))
        name = (m.group(2) or "FILLER").upper()
        rest = m.group(3)
        if level in (66, 77, 88) and level != 88:
            continue
        if level == 88:
            vals = re.findall(r"VALUES?\s+(?:ARE\s+)?(.+)$", rest, re.I)
            parent = stack[-1][1] if stack else None
            items.append(DataItem(88, name, "", "", vals[0].strip() if vals else None, ln, parent))
            continue
        while stack and stack[-1][0] >= level:
            stack.pop()
        parent = stack[-1][1] if stack else None
        stack.append((level, name))
        pm = _PIC_RE.search(rest)
        sign = ""
        if re.search(r"SIGN\s+(IS\s+)?LEADING\s+SEPARATE", rest, re.I):
            sign = "leading"
        elif re.search(r"SIGN\s+(IS\s+)?TRAILING\s+SEPARATE", rest, re.I):
            sign = "trailing"
        vm = re.search(r"VALUE\s+(?:IS\s+)?(.+)$", rest, re.I)
        items.append(DataItem(level, name, pm.group(1) if pm else "", sign,
                              vm.group(1).strip() if vm else None, ln, parent))
    return items


def _field_from_pic(item: DataItem, offset: int) -> Field:
    pic = _expand_pic(item.pic)
    if re.fullmatch(r"[XA]+", pic):
        return Field(item.name, "alnum", offset, len(pic), pic=item.pic, line=item.line)
    m = re.fullmatch(r"(S?)(9*)(?:V(9*))?", pic)
    if not m or not (m.group(2) or m.group(3)):
        raise CobolContractError(f"{item.name}: unsupported PIC '{item.pic}'")
    signed = bool(m.group(1))
    ints, frac = len(m.group(2)), len(m.group(3) or "")
    if signed and not item.sign_sep:
        raise CobolContractError(
            f"{item.name}: signed field requires SIGN LEADING|TRAILING SEPARATE (explicit sign character)")
    length = ints + frac + (1 if signed else 0)
    return Field(item.name, "numeric", offset, length, digits=ints + frac, scale=frac,
                 signed=signed, sign_position=item.sign_sep, pic=item.pic, line=item.line)


def build_layout(items: list[DataItem], group: str) -> Layout:
    kids = [i for i in items if i.parent == group and i.level != 88]
    if not any(i.name == group and i.level == 1 for i in items):
        raise CobolContractError(f"missing 01-level record {group}")
    if not kids:
        raise CobolContractError(f"{group} has no elementary fields")
    fields, off = [], 0
    for k in kids:
        if not k.pic:
            raise CobolContractError(f"{group}.{k.name}: nested groups unsupported; use flat 05-level fields")
        f = _field_from_pic(k, off)
        for c in items:
            if c.level == 88 and c.parent == k.name and c.value:
                f.conditions += [a or b or c2 for a, b, c2 in re.findall(
                    r'"([^"]*)"|\'([^\']*)\'|(-?\d+(?:\.\d+)?)', c.value)]
        fields.append(f)
        off += f.length
    return Layout(group, fields)


# ---------------------------------------------------------------- rules

_NUM = r"-?\d+(?:\.\d+)?"


@dataclass
class Rule:
    id: str
    paragraph: str
    kind: str  # condition | compute | assignment | when
    text: str
    line: int
    fields: list[str]
    literals: list[str]

    def to_json(self) -> dict[str, Any]:
        return self.__dict__.copy()


def _is_para(t: str) -> bool:
    """Paragraph header: a lone name + period starting in Area A (cols 8-11)."""
    lead = len(t) - len(t.lstrip())
    name = t.strip()
    return (lead <= 4 and bool(re.fullmatch(r"[A-Z0-9-]+\.", name, re.I))
            and not name.upper().startswith("END-"))


def _statements(lines: list[tuple[int, str]]) -> list[tuple[int, str, str]]:
    """Return (line, paragraph, statement-text) for IF/WHEN/COMPUTE/MOVE."""
    proc = False
    para = ""
    out: list[tuple[int, str, str]] = []
    pending: tuple[int, str] | None = None
    for ln, t in lines:
        up = t.strip()
        if up.upper().startswith("PROCEDURE DIVISION"):
            proc = True
            continue
        if not proc:
            continue
        if _is_para(t):
            para = up[:-1].upper()
            continue
        # multi-line COMPUTE: join until next keyword
        if pending:
            if re.match(r"(IF|ELSE|END-|MOVE|COMPUTE|PERFORM|EVALUATE|WHEN|DISPLAY|OPEN|CLOSE|STOP|READ)\b", up, re.I):
                out.append((pending[0], para, pending[1]))
                pending = None
            else:
                pending = (pending[0], pending[1] + " " + up)
                continue
        if re.match(r"(IF|WHEN|MOVE|COMPUTE|EVALUATE|END-EVALUATE)\b", up, re.I):
            if up.upper().startswith("COMPUTE") or up.upper().startswith("IF"):
                pending = (ln, up)
            else:
                out.append((ln, para, up))
    if pending:
        out.append((pending[0], para, pending[1]))
    return out


def extract_rules(lines: list[tuple[int, str]], field_names: set[str]) -> list[Rule]:
    rules: list[Rule] = []
    subjects: list[str] = []
    n = 0
    for ln, para, st in _statements(lines):
        word = st.split()[0].upper().rstrip(".")
        if word == "EVALUATE":
            subjects.append(st.split()[1].upper().rstrip("."))
            continue
        if word == "END-EVALUATE":
            if subjects:
                subjects.pop()
            continue
        n += 1
        kind = {"IF": "condition", "WHEN": "when", "COMPUTE": "compute", "MOVE": "assignment"}[word]
        text = re.sub(r"\s+", " ", st).strip()
        found = {t for t in re.findall(r"[A-Z][A-Z0-9-]+", text.upper()) if t in field_names}
        if word == "WHEN" and subjects:
            found.add(subjects[-1])
        names = sorted(found)
        lits = re.findall(rf"(?<![A-Z0-9-])({_NUM})(?![A-Z0-9-])", text)
        lits += re.findall(r'"([^"]*)"', text)
        rules.append(Rule(f"R{n:03d}", para, kind, text, ln, names, lits))
    return rules


@dataclass
class ProgramAnalysis:
    program_id: str
    input: Layout
    output: Layout
    working_fields: list[dict[str, Any]]
    paragraphs: list[dict[str, Any]]
    rules: list[Rule]
    numeric_literals: list[Decimal]
    reject_codes: list[str]
    operations: list[str]

    def to_json(self) -> dict[str, Any]:
        return {
            "program_id": self.program_id,
            "input": {"group": self.input.group, "width": self.input.width,
                      "fields": [f.to_json() for f in self.input.fields]},
            "output": {"group": self.output.group, "width": self.output.width,
                       "fields": [f.to_json() for f in self.output.fields]},
            "working_fields": self.working_fields,
            "paragraphs": self.paragraphs,
            "rules": [r.to_json() for r in self.rules],
            "numeric_literals": sorted({str(x) for x in self.numeric_literals}, key=Decimal),
            "reject_codes": self.reject_codes,
            "operations": self.operations,
        }


def analyze(src: str) -> ProgramAnalysis:
    lines = clean_source(src)
    pid = "UNKNOWN"
    for _, t in lines:
        m = re.match(r"\s*PROGRAM-ID\.\s+([A-Z0-9-]+)", t, re.I)
        if m:
            pid = m.group(1).upper()
            break
    items = _parse_data(lines)
    inp = build_layout(items, "IN-REC")
    out = build_layout(items, "OUT-REC")
    if not any(re.search(r"ASSIGN\s+TO\s+KEYBOARD", t, re.I) for _, t in lines):
        raise CobolContractError("input must be read from stdin: SELECT ... ASSIGN TO KEYBOARD ... LINE SEQUENTIAL")
    if not any(re.match(r"\s*DISPLAY\s+OUT-REC", t, re.I) for _, t in lines):
        raise CobolContractError("program must DISPLAY OUT-REC once per input record")
    names = {i.name for i in items}
    rules = extract_rules(lines, names)
    paragraphs = []
    proc_started = False
    cur = None
    for ln, t in lines:
        if t.upper().strip().startswith("PROCEDURE DIVISION"):
            proc_started = True
            continue
        if proc_started and _is_para(t):
            if cur:
                cur["end_line"] = ln - 1
            cur = {"name": t.strip()[:-1].upper(), "line": ln, "end_line": ln}
            paragraphs.append(cur)
        elif cur:
            cur["end_line"] = ln
    lits: set[Decimal] = set()
    for r in rules:
        for x in r.literals:
            try:
                lits.add(Decimal(x))
            except Exception:
                pass
    reject = sorted({m for _, t in lines for m in re.findall(r'MOVE\s+"(R\d\d)"', t)})
    ops: list[str] = []
    for f in inp.fields:
        if f.name.endswith("-OP"):
            ops = sorted({m for r in rules for m in r.literals if r.kind == "when" and len(m) == 3 and m.isalpha()}
                         | set(f.conditions))
    working = [
        {"name": i.name, "pic": i.pic, "line": i.line, "value": i.value}
        for i in items if i.level in (1, 77) and i.pic and i.name not in ("IN-REC", "OUT-REC")
    ]
    return ProgramAnalysis(pid, inp, out, working, paragraphs, rules, sorted(lits), reject, ops)
