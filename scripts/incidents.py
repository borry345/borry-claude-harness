#!/usr/bin/env python3
"""INCIDENTS.md incident helper: add / resolve / open. Stdlib only.

- `add`     appends one new entry (status 미분석, 사고 line only). Never touches existing bytes.
- `resolve` fills in 원인 (and optionally 해결) of ONE existing entry and updates the status word
            in that entry's header. Every byte outside that entry stays identical (checked after
            writing; the original is restored if the check fails). Refuses to replace a non-empty
            원인/해결 unless --overwrite. --dry-run prints the entry as it would become, writes nothing.
- `open`    read-only: lists entries whose status is 미분석 / 추정 / 미해결.

Text for resolve may be given inline, as `-` (stdin, once) or as `@path` (UTF-8 file).
All text is flattened to one line (whitespace runs, tabs and newlines become one space), as in `add`.
"""
import argparse
import datetime
import os
import re
import sys

HEADER_RE = re.compile(r"^## #(\d+)\b")
OPEN_STATUSES = ("미분석", "추정", "미해결")
ALL_STATUSES = ("미분석", "추정", "미해결", "해결됨", "해결 안 함")
SEP = " — "  # " — "
CAUSE_RE = re.compile(r"^- 원인:\s*(.*)$")
FIX_RE = re.compile(r"^- 해결:\s*(.*)$")


def out(msg):
    sys.stdout.write(msg + "\n")


def fail(msg):
    out(msg)
    return 1


def detect_eol(data, folder):
    """Majority style of existing bytes; fall back to CLAUDE.md, then OS default."""
    crlf = data.count(b"\r\n")
    lf = data.count(b"\n") - crlf
    if crlf > lf:
        return b"\r\n"
    if lf > crlf:
        return b"\n"
    claude = os.path.join(folder, "CLAUDE.md")
    if os.path.isfile(claude):
        with open(claude, "rb") as f:
            cd = f.read()
        c_crlf = cd.count(b"\r\n")
        c_lf = cd.count(b"\n") - c_crlf
        if c_crlf > c_lf:
            return b"\r\n"
        if c_lf > c_crlf:
            return b"\n"
    return b"\r\n" if os.name == "nt" else b"\n"


def next_number(text):
    nums = []
    for line in text.splitlines():
        m = HEADER_RE.match(line)
        if m:
            nums.append(int(m.group(1)))
    return (max(nums) + 1) if nums else 1


def trailing_eols(data):
    """Number of line breaks in the trailing run of CR/LF bytes."""
    n = 0
    i = len(data)
    while i > 0 and data[i - 1:i] in (b"\r", b"\n"):
        if data[i - 1:i] == b"\n":
            n += 1
        i -= 1
    return n


def parse_body(text):
    lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    if not lines:
        return "", ""
    return lines[0], " ".join(lines[1:])


def clean(s):
    return " ".join((s or "").split())


def verify(orig, new, eol):
    if not new.startswith(orig) or b"\r\r" in new:
        return False
    added = new[len(orig):]
    if eol == b"\r\n":
        return added.count(b"\n") == added.count(b"\r\n")
    return b"\r" not in added


def cmd_add(args, path):
    if args.title is not None or args.incident is not None:
        title, incident = clean(args.title), clean(args.incident)
    else:
        raw = sys.stdin.buffer.read().decode("utf-8-sig")
        title, incident = parse_body(raw)
        title, incident = clean(title), clean(incident)
    if not title or not incident:
        return fail("제목과 사고 내용이 모두 필요합니다. 아무것도 쓰지 않았습니다.")

    existed = os.path.isfile(path)
    orig = b""
    if existed:
        with open(path, "rb") as f:
            orig = f.read()
    folder = os.path.dirname(os.path.abspath(path))
    eol = detect_eol(orig, folder)
    num = next_number(orig.decode("utf-8", errors="replace"))
    date = args.date or datetime.date.today().isoformat()

    entry = "## #%d %s (%s)%s미분석" % (num, title, date, SEP)
    entry += "\n- 사고: %s" % incident
    entry_b = entry.encode("utf-8").replace(b"\n", eol)

    if not existed or not orig:
        prefix = "# 사고 기록".encode("utf-8") + eol + eol if not existed else b""
        add = prefix + entry_b + eol
    else:
        have = trailing_eols(orig)
        add = eol * max(0, 2 - have) + entry_b + eol
    new = orig + add

    if not verify(orig, new, eol):
        return fail("개행 검증 실패. 아무것도 쓰지 않았습니다.")
    try:
        with open(path, "wb") as f:
            f.write(new)
        with open(path, "rb") as f:
            check = f.read()
        if check != new or not verify(orig, check, eol):
            raise OSError("verify")
    except OSError:
        if existed:
            with open(path, "wb") as f:
                f.write(orig)
        elif os.path.exists(path):
            os.remove(path)
        return fail("쓰기 검증 실패. 원본을 복구했습니다.")
    out("#%d 추가 — %s" % (num, os.path.basename(path)))
    return 0


# ---- resolve -------------------------------------------------------------

def split_lines(data):
    """bytes -> list of [content, ending]; ending is CRLF, LF or b'' (last line only).
    b"".join(c + e) reproduces data exactly."""
    pieces = data.split(b"\n")
    lines = []
    for i, p in enumerate(pieces):
        if i == len(pieces) - 1:
            if p:
                lines.append([p, b""])
        elif p.endswith(b"\r"):
            lines.append([p[:-1], b"\r\n"])
        else:
            lines.append([p, b"\n"])
    return lines


def dec(b):
    return b.decode("utf-8", errors="replace")


def locate_entry(lines, num):
    """-> (i0, last) line indexes of the entry (last = last non-blank line), or an error string."""
    hits = []
    for i, (c, _e) in enumerate(lines):
        m = HEADER_RE.match(dec(c))
        if m and int(m.group(1)) == num:
            hits.append(i)
    if not hits:
        return "#%d 항목을 찾을 수 없습니다. 아무것도 쓰지 않았습니다." % num
    if len(hits) > 1:
        return "#%d 번호가 여러 번 나옵니다. 아무것도 쓰지 않았습니다." % num
    i0 = hits[0]
    j = i0 + 1
    while j < len(lines) and not dec(lines[j][0]).startswith("## "):
        j += 1
    last = j - 1
    while last > i0 and not lines[last][0].strip():
        last -= 1
    return i0, last


def split_header(text):
    """'## #N title (date) — status[ · scope]' -> (before_status, status, after_status) or None."""
    if SEP not in text:
        return None
    head, tail = text.rsplit(SEP, 1)
    for st in ALL_STATUSES:
        if tail == st or tail.startswith(st + " "):
            return head + SEP, st, tail[len(st):]
    return None


def read_text_arg(value, stdin_state):
    """Inline text, '-' for stdin (once), '@path' for a UTF-8 file. -> (text, error)."""
    if value == "-":
        if stdin_state["used"]:
            return None, "stdin(-)은 한 번만 쓸 수 있습니다. 아무것도 쓰지 않았습니다."
        stdin_state["used"] = True
        return sys.stdin.buffer.read().decode("utf-8-sig"), None
    if value.startswith("@") and len(value) > 1:
        try:
            with open(value[1:], "rb") as f:
                return f.read().decode("utf-8-sig"), None
        except (OSError, UnicodeDecodeError):
            return None, "파일을 읽을 수 없습니다: %s. 아무것도 쓰지 않았습니다." % value[1:]
    return value, None


def verify_resolve(orig, new, start, end, built, eol):
    """Bytes outside the edited entry identical; edited span is exactly `built`; no CR damage."""
    tail = orig[end:]
    if not new.startswith(orig[:start]) or not new.endswith(tail):
        return False
    if len(new) != start + len(built) + len(tail) or new[start:start + len(built)] != built:
        return False
    if b"\r\r" in built:
        return False
    old_mid = orig[start:end]
    lone_new = built.count(b"\r") - built.count(b"\r\n")
    lone_old = old_mid.count(b"\r") - old_mid.count(b"\r\n")
    return lone_new <= lone_old


def cmd_resolve(args, path):
    if not os.path.isfile(path):
        return fail("%s 파일이 없습니다. 아무것도 쓰지 않았습니다." % path)
    stdin_state = {"used": False}
    texts = {}
    for key in ("cause", "confirmed", "fix"):
        val = getattr(args, key)
        if val is None:
            texts[key] = None
            continue
        t, err = read_text_arg(val, stdin_state)
        if err:
            return fail(err)
        texts[key] = clean(t)

    cause, how, fix = texts["cause"], texts["confirmed"], texts["fix"]
    if not cause:
        return fail("--cause(원인 내용)가 필요합니다. 아무것도 쓰지 않았습니다.")
    if args.guess and args.confirmed is not None:
        return fail("--confirmed와 --guess는 함께 쓸 수 없습니다. 아무것도 쓰지 않았습니다.")
    if not args.guess and args.confirmed is None:
        return fail("원인이 확인됐는지 밝혀야 합니다: --confirmed <확인한 방법> 또는 --guess. 아무것도 쓰지 않았습니다.")
    if not args.guess and not how:
        return fail("--confirmed에는 확인한 방법이 필요합니다. 아무것도 쓰지 않았습니다.")
    if args.fix is not None and not fix:
        return fail("--fix가 비어 있습니다. 해결을 모르면 --fix를 생략하세요. 아무것도 쓰지 않았습니다.")
    if args.status is not None and args.status not in ALL_STATUSES:
        return fail("알 수 없는 상태: %s (가능: %s). 아무것도 쓰지 않았습니다." % (args.status, " / ".join(ALL_STATUSES)))

    with open(path, "rb") as f:
        orig = f.read()
    if orig.startswith(b"\xef\xbb\xbf"):
        return fail("파일이 BOM으로 시작합니다. 아무것도 쓰지 않았습니다.")
    lines = split_lines(orig)
    loc = locate_entry(lines, args.number)
    if isinstance(loc, str):
        return fail(loc)
    i0, last = loc
    try:
        header = lines[i0][0].decode("utf-8")
    except UnicodeDecodeError:
        return fail("#%d 머리줄을 읽을 수 없습니다. 아무것도 쓰지 않았습니다." % args.number)
    parts = split_header(header)
    if parts is None:
        return fail("#%d 머리줄 형식이 맞지 않습니다 (\"… — 상태 · 범위\" 필요). 아무것도 쓰지 않았습니다." % args.number)
    before, _old_status, after = parts

    body = [list(x) for x in lines[i0 + 1:last + 1]]
    texts_b = [dec(c) for c, _ in body]
    ci = [i for i, t in enumerate(texts_b) if t.startswith("- 원인:")]
    fi = [i for i, t in enumerate(texts_b) if t.startswith("- 해결:")]
    if len(ci) > 1 or len(fi) > 1:
        return fail("#%d 항목에 원인 또는 해결 줄이 여러 개입니다. 아무것도 쓰지 않았습니다." % args.number)
    ci = ci[0] if ci else None
    fi = fi[0] if fi else None
    old_cause = CAUSE_RE.match(texts_b[ci]).group(1).strip() if ci is not None else ""
    old_fix = FIX_RE.match(texts_b[fi]).group(1).strip() if fi is not None else ""
    if (old_cause or old_fix) and not args.overwrite:
        return fail("#%d 항목에 이미 %s이(가) 있습니다. 덮어쓰려면 --overwrite. 아무것도 쓰지 않았습니다."
                    % (args.number, " / ".join(n for n, v in (("원인", old_cause), ("해결", old_fix)) if v)))

    has_fix = bool(fix) or bool(old_fix)
    if args.status is not None:
        status = args.status
    elif args.guess:
        status = "추정"
    elif has_fix:
        status = "해결됨"
    else:
        status = "미해결"
    if status == "해결됨" and not has_fix:
        return fail("해결 내용 없이 상태를 해결됨으로 할 수 없습니다 (--fix 필요). 아무것도 쓰지 않았습니다.")

    eol = detect_eol(orig, os.path.dirname(os.path.abspath(path)))
    mark = "(추정)" if args.guess else "(확인됨%s%s)" % (SEP, how)
    cause_c = ("- 원인: %s %s" % (cause, mark)).encode("utf-8")
    if ci is not None:
        body[ci][0] = cause_c
    else:
        si = next((i for i, t in enumerate(texts_b) if t.startswith("- 사고:")), -1)
        ci = si + 1
        body.insert(ci, [cause_c, eol])
        if fi is not None and fi >= ci:
            fi += 1
    if fix:
        fix_c = ("- 해결: %s" % fix).encode("utf-8")
        if fi is not None:
            body[fi][0] = fix_c
        else:
            body.insert(ci + 1, [fix_c, eol])

    new_lines = [[(before + status + after).encode("utf-8"), lines[i0][1]]] + body
    if lines[last][1] == b"":  # entry ends the file without a final newline: keep that
        for ln in new_lines[:-1]:
            if ln[1] == b"":
                ln[1] = eol
        new_lines[-1][1] = b""
    built = b"".join(c + e for c, e in new_lines)
    start = sum(len(c) + len(e) for c, e in lines[:i0])
    end = start + sum(len(c) + len(e) for c, e in lines[i0:last + 1])
    new = orig[:start] + built + orig[end:]

    if not verify_resolve(orig, new, start, end, built, eol):
        return fail("개행·범위 검증 실패. 아무것도 쓰지 않았습니다.")
    if args.dry_run:
        out("[dry-run] 쓰지 않음 — #%d 상태 %s" % (args.number, status))
        for c, _e in new_lines:
            out(dec(c))
        return 0
    try:
        with open(path, "wb") as f:
            f.write(new)
        with open(path, "rb") as f:
            check = f.read()
        if check != new or not verify_resolve(orig, check, start, end, built, eol):
            raise OSError("verify")
    except OSError:
        with open(path, "wb") as f:
            f.write(orig)
        return fail("쓰기 검증 실패. 원본을 복구했습니다.")
    out("#%d 갱신 — 상태 %s — %s" % (args.number, status, os.path.basename(path)))
    return 0


def is_open(header):
    if SEP not in header:
        return False
    tail = header.rsplit(SEP, 1)[1].split()
    return bool(tail) and tail[0] in OPEN_STATUSES


def cmd_open(args, path):
    shown = []
    if os.path.isfile(path):
        with open(path, "rb") as f:
            text = f.read().decode("utf-8", errors="replace")
        cur = None
        for line in text.splitlines():
            if HEADER_RE.match(line):
                cur = [line] if is_open(line) else None
                if cur is not None:
                    shown.append(cur)
            elif line.startswith("## "):
                cur = None
            elif cur is not None and line.startswith("- "):
                cur.append(line)
    if not shown:
        out("열린 사고 없음")
    else:
        for entry in shown:
            for line in entry:
                out(line)
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(description="INCIDENTS.md 사고 기록 도우미")
    p.add_argument("--file", default="INCIDENTS.md", help="대상 파일 (기본 INCIDENTS.md)")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="사고 항목 추가 (stdin 또는 --title/--incident)")
    a.add_argument("--title")
    a.add_argument("--incident")
    a.add_argument("--date", help="YYYY-MM-DD (기본 오늘)")
    r = sub.add_parser("resolve", help="한 항목의 원인·해결을 채우고 상태 갱신")
    r.add_argument("number", type=int, help="사고 번호")
    r.add_argument("--cause", help="원인 내용 (`-`=stdin, `@경로`=파일)")
    r.add_argument("--confirmed", help="원인을 확인한 방법 (`-`/`@경로` 가능). 확인됨으로 기록")
    r.add_argument("--guess", action="store_true", help="원인이 추정임. 추정으로 기록")
    r.add_argument("--fix", help="해결 내용 (생략 가능, `-`/`@경로` 가능)")
    r.add_argument("--status", help="상태 지정: " + " / ".join(ALL_STATUSES)
                   + " (기본: 확인됨+해결=해결됨, 추정=추정, 확인됨·해결 없음=미해결)")
    r.add_argument("--overwrite", action="store_true", help="이미 있는 원인/해결을 덮어씀")
    r.add_argument("--dry-run", action="store_true", help="바뀔 항목만 출력, 쓰지 않음")
    sub.add_parser("open", help="미분석/추정/미해결 항목 출력")
    args = p.parse_args(argv)
    path = args.file
    if args.cmd == "add":
        return cmd_add(args, path)
    if args.cmd == "resolve":
        return cmd_resolve(args, path)
    return cmd_open(args, path)


if __name__ == "__main__":
    sys.exit(main())
