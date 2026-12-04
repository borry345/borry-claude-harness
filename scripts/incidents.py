#!/usr/bin/env python3
"""INCIDENTS.md 사고 대기열 도우미: list / add / again / close. Stdlib only.

INCIDENTS.md는 아직 장치(훅·스킬·규칙)로 옮기지 못한 실수의 대기열이다. 옮기면 항목을 지운다.

- `list [--full]`  읽기 전용. 열린 항목을 `#번호 제목 — N회` 한 줄씩. --full은 항목 전문.
- `add`            새 항목(1회)을 파일 끝에 붙인다. 같은 제목의 열린 항목이 있으면 거부하고 again을 안내한다.
- `again <번호>`    머리줄의 횟수를 하나 올리고 `- 다시 (날짜): 한 줄`을 항목 끝에 덧붙인다.
- `close <번호>`    항목을 지우고, 지운 내용을 보여 준다(커밋 메시지의 "왜"에 옮기는 용도).

번호는 다시 쓰이지 않는다: 파일 윗줄 `다음 번호: N`이 지운 번호까지 기억한다(없으면 add/close가 만든다).
쓰는 명령은 바뀐 곳 밖의 바이트가 그대로인지 쓰기 전후로 검증하고, 어긋나면 원본으로 되돌린다.
파일의 줄바꿈(CRLF/LF)을 그대로 따른다. 옛 양식 항목(머리줄에 상태·범위가 붙은 것)은 list에 `옛 양식`으로
보이고 close로만 지운다.

`open_entries(path)`는 다른 모듈(scripts/harness_hook/modes.py)이 경로로 불러 쓰는 함수다.
"""
import argparse
import datetime
import os
import re
import sys

HEADER_RE = re.compile(r"^## #(\d+)\b")
OLD_HEAD_RE = re.compile(r"^## #(\d+)\b ?(.*)$")
NEW_RE = re.compile(r"^## #(\d+) (.+) \((\d{4}-\d{2}-\d{2})\) — (\d+)회$")
NEXT_RE = re.compile(r"^다음 번호:\s*(\d*)")
OLD_STATUSES = ("미분석", "추정", "미해결", "해결됨", "해결 안 함")
SEP = " — "  # " — "
TITLE_LINE = "# 사고 대기열"
OLD_TITLE = "# 사고 기록"
NOTHING = "아무것도 쓰지 않았습니다."


def out(msg):
    sys.stdout.write(msg + "\n")


def fail(msg):
    out(msg)
    return 1


def dec(b):
    return b.decode("utf-8", errors="replace")


def clean(s):
    return " ".join((s or "").split())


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


def trailing_eols(data):
    """Number of line breaks in the trailing run of CR/LF bytes."""
    n = 0
    i = len(data)
    while i > 0 and data[i - 1:i] in (b"\r", b"\n"):
        if data[i - 1:i] == b"\n":
            n += 1
        i -= 1
    return n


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


def offsets(lines):
    offs = [0]
    for c, e in lines:
        offs.append(offs[-1] + len(c) + len(e))
    return offs


# ---- parsing (read-only) -------------------------------------------------

def text_lines(text):
    out_lines = text.split("\n")
    if out_lines and out_lines[-1] == "":
        out_lines.pop()
    return [ln[:-1] if ln.endswith("\r") else ln for ln in out_lines]


def parse_entries(text):
    """-> list of dicts in file order: num, title, count (None = old format), head, body ('- ' lines)."""
    entries = []
    cur = None
    for line in text_lines(text):
        m = HEADER_RE.match(line)
        if m:
            nm = NEW_RE.match(line)
            if nm:
                cur = {"num": int(nm.group(1)), "title": nm.group(2), "count": int(nm.group(4)), "head": line, "body": []}
            else:
                cur = {"num": int(m.group(1)), "title": OLD_HEAD_RE.match(line).group(2), "count": None,
                       "head": line, "body": []}
            entries.append(cur)
        elif line.startswith("## "):
            cur = None
        elif cur is not None and line.startswith("- "):
            cur["body"].append(line)
    return entries


def open_entries(path):
    """Return a list of (number: int, title: str, count: int or None) in file order.
    count is None for an old-format entry (heading matches ^## #(\\d+)\\b but not the new pattern).
    Returns [] when the file is missing or unreadable. Never raises."""
    try:
        with open(path, "rb") as f:
            text = f.read().decode("utf-8", errors="replace")
        return [(e["num"], e["title"], e["count"]) for e in parse_entries(text)]
    except Exception:
        return []


def find_next(lines):
    """-> (line index, value) of the `다음 번호: N` line above the first entry, or None."""
    for i, (c, _e) in enumerate(lines):
        t = dec(c)
        if t.startswith("## "):
            return None
        m = NEXT_RE.match(t)
        if m:
            return i, int(m.group(1) or 0)
    return None


def max_number(lines):
    nums = [int(m.group(1)) for m in (HEADER_RE.match(dec(c)) for c, _e in lines) if m]
    return max(nums) if nums else 0


def locate_entry(lines, num):
    """-> (i0, last) line indexes of the entry (last = last non-blank line), or an error string."""
    hits = []
    for i, (c, _e) in enumerate(lines):
        m = HEADER_RE.match(dec(c))
        if m and int(m.group(1)) == num:
            hits.append(i)
    if not hits:
        return "#%d 항목을 찾을 수 없습니다. %s" % (num, NOTHING)
    if len(hits) > 1:
        return "#%d 번호가 여러 번 나옵니다. %s" % (num, NOTHING)
    i0 = hits[0]
    j = i0 + 1
    while j < len(lines) and not dec(lines[j][0]).startswith("## "):
        j += 1
    last = j - 1
    while last > i0 and not lines[last][0].strip():
        last -= 1
    return i0, last


# ---- editing -------------------------------------------------------------

def top_edit(orig, lines, eol, value):
    """Edit that makes the `다음 번호` line say `value` (creating it under the title), or None."""
    text = ("다음 번호: %d" % value).encode("utf-8")
    found = find_next(lines)
    offs = offsets(lines)
    if found is not None:
        i, cur = found
        if cur == value and dec(lines[i][0]).strip() == "다음 번호: %d" % value:
            return None
        return (offs[i], offs[i] + len(lines[i][0]), text)
    if lines and dec(lines[0][0]).startswith("## "):  # no title line at all
        return (0, 0, text + eol + eol)
    if lines and lines[0][1] == b"":  # a single title line without a final newline
        return (len(orig), len(orig), eol + eol + text + eol)
    ins = eol + text + eol
    if len(lines) > 1 and lines[1][0].strip():
        ins += eol
    return (offs[1] if lines else 0, offs[1] if lines else 0, ins)


def title_edit(lines):
    """The old title line `# 사고 기록` (exactly) becomes `# 사고 대기열`; nothing else is a title to rename."""
    if lines and lines[0][0] == OLD_TITLE.encode("utf-8"):
        return (0, len(lines[0][0]), TITLE_LINE.encode("utf-8"))
    return None


def apply_edits(orig, edits):
    parts = []
    pos = 0
    for s, e, b in sorted(edits, key=lambda x: (x[0], x[1])):
        if s < pos:
            raise ValueError("overlap")
        parts.append(orig[pos:s])
        parts.append(b)
        pos = e
    parts.append(orig[pos:])
    return b"".join(parts)


def _bare_lf(b):
    return b.count(b"\n") - b.count(b"\r\n")


def _lone_cr(b):
    return b.count(b"\r") - b.count(b"\r\n")


def verify_edits(orig, new, edits, eol):
    """new is exactly orig with the edits applied; the edited spans do not add line-break damage."""
    try:
        if new != apply_edits(orig, edits):
            return False
    except ValueError:
        return False
    for s, e, b in edits:
        old = orig[s:e]
        if b"\r\r" in b or _lone_cr(b) > _lone_cr(old):
            return False
        if eol == b"\r\n" and _bare_lf(b) > _bare_lf(old):
            return False
        if eol == b"\n" and b.count(b"\r\n") > old.count(b"\r\n"):
            return False
    return True


def read_back(path):
    with open(path, "rb") as f:
        return f.read()


def write_checked(path, orig, existed, edits, eol):
    """Apply edits, verify, write, read back and verify again. -> exit code (messages already printed)."""
    try:
        new = apply_edits(orig, edits)
    except ValueError:
        return fail("개행 검증 실패. %s" % NOTHING)
    if not verify_edits(orig, new, edits, eol):
        return fail("개행 검증 실패. %s" % NOTHING)
    try:
        with open(path, "wb") as f:
            f.write(new)
        check = read_back(path)
        if check != new or not verify_edits(orig, check, edits, eol):
            raise OSError("verify")
    except OSError:
        try:
            if existed:
                with open(path, "wb") as f:
                    f.write(orig)
            elif os.path.exists(path):
                os.remove(path)
        except OSError:
            return fail("쓰기 검증 실패. 원본 복구에도 실패했습니다: %s" % path)
        return fail("쓰기 검증 실패. 원본을 복구했습니다.")
    return 0


def read_orig(path):
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return f.read()


# ---- commands ------------------------------------------------------------

def parse_body(text):
    lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    if not lines:
        return "", ""
    return lines[0], " ".join(lines[1:])


def cmd_add(args, path):
    if args.title is not None or args.incident is not None:
        title, incident = clean(args.title), clean(args.incident)
    else:
        raw = sys.stdin.buffer.read().decode("utf-8-sig")
        title, incident = parse_body(raw)
        title, incident = clean(title), clean(incident)
    if not title or not incident:
        return fail("제목과 사고 내용이 모두 필요합니다. %s" % NOTHING)

    data = read_orig(path)
    existed = data is not None
    orig = data or b""
    folder = os.path.dirname(os.path.abspath(path))
    eol = detect_eol(orig, folder)
    lines = split_lines(orig)
    for e in parse_entries(dec(orig)):
        if e["count"] is not None and clean(e["title"]) == title:
            return fail("같은 제목의 항목 #%d이 있습니다. 같은 실수면 again %d. %s" % (e["num"], e["num"], NOTHING))

    found = find_next(lines)
    num = max(found[1] if found else 0, max_number(lines) + 1)
    date = args.date or datetime.date.today().isoformat()
    entry = ("## #%d %s (%s)%s1회\n- 사고: %s" % (num, title, date, SEP, incident)).encode("utf-8").replace(b"\n", eol)

    if not orig:
        built = (TITLE_LINE.encode("utf-8") + eol + eol + ("다음 번호: %d" % (num + 1)).encode("utf-8")
                 + eol + eol + entry + eol)
        edits = [(0, 0, built)]
    else:
        edits = []
        if title_edit(lines):
            edits.append(title_edit(lines))
        te = top_edit(orig, lines, eol, num + 1)
        have = trailing_eols(orig)
        tail = (len(orig), len(orig))
        if te is not None and (te[0], te[1]) == tail:  # merge with the append
            have = trailing_eols(te[2])
            edits.append((tail[0], tail[1], te[2] + eol * max(0, 2 - have) + entry + eol))
        else:
            if te is not None:
                edits.append(te)
            edits.append((tail[0], tail[1], eol * max(0, 2 - have) + entry + eol))
    rc = write_checked(path, orig, existed, edits, eol)
    if rc:
        return rc
    out("#%d 추가 — %s (1회)" % (num, os.path.basename(path)))
    return 0


def header_state(text):
    """'new' | 'old' | 'bad' for a `## #N …` line."""
    if NEW_RE.match(text):
        return "new"
    if SEP in text:
        tail = text.rsplit(SEP, 1)[1]
        if any(tail == st or tail.startswith(st + " ") for st in OLD_STATUSES):
            return "old"
    return "bad"


def cmd_again(args, path):
    if args.note is not None:
        note = clean(args.note)
    else:
        note = clean(sys.stdin.buffer.read().decode("utf-8-sig"))
    if not note:
        return fail("다시 일어난 일을 한 줄로 적어야 합니다 (--note 또는 stdin). %s" % NOTHING)
    orig = read_orig(path)
    if orig is None:
        return fail("%s 파일이 없습니다. %s" % (path, NOTHING))
    lines = split_lines(orig)
    loc = locate_entry(lines, args.number)
    if isinstance(loc, str):
        return fail(loc)
    i0, last = loc
    head = dec(lines[i0][0])
    state = header_state(head)
    if state == "old":
        return fail("#%d 옛 양식 항목입니다. close로 지우고 add로 다시 적으세요. %s" % (args.number, NOTHING))
    if state == "bad":
        return fail("#%d 머리줄 형식이 맞지 않습니다 (\"## #번호 제목 (날짜) — N회\" 필요). %s" % (args.number, NOTHING))
    m = NEW_RE.match(head)
    count = int(m.group(4)) + 1
    date = args.date or datetime.date.today().isoformat()
    eol = detect_eol(orig, os.path.dirname(os.path.abspath(path)))

    new_head = ("## #%d %s (%s)%s%d회" % (int(m.group(1)), m.group(2), m.group(3), SEP, count)).encode("utf-8")
    added = ("- 다시 (%s): %s" % (date, note)).encode("utf-8")
    new_lines = [[new_head, lines[i0][1]]] + [list(x) for x in lines[i0 + 1:last + 1]]
    if new_lines[-1][1] == b"":  # entry ends the file without a final newline: keep that
        new_lines[-1][1] = eol
        new_lines.append([added, b""])
    else:
        new_lines.append([added, new_lines[-1][1]])
    built = b"".join(c + e for c, e in new_lines)
    offs = offsets(lines)
    edits = [(offs[i0], offs[last + 1], built)]
    if title_edit(lines):
        edits.append(title_edit(lines))
    rc = write_checked(path, orig, True, edits, eol)
    if rc:
        return rc
    out("#%d 횟수 %d회 — %s" % (args.number, count, os.path.basename(path)))
    if count >= 2:
        out("장치로 옮길 차례입니다 (incidents 스킬 \"장치로 옮길 때\")")
    return 0


def cmd_close(args, path):
    orig = read_orig(path)
    if orig is None:
        return fail("%s 파일이 없습니다. %s" % (path, NOTHING))
    lines = split_lines(orig)
    loc = locate_entry(lines, args.number)
    if isinstance(loc, str):
        return fail(loc)
    i0, last = loc
    eol = detect_eol(orig, os.path.dirname(os.path.abspath(path)))
    found = find_next(lines)
    value = max(found[1] if found else 0, max_number(lines) + 1)
    offs = offsets(lines)
    first = i0 - 1 if i0 >= 2 and not lines[i0 - 1][0].strip() else i0
    edits = []
    if title_edit(lines):
        edits.append(title_edit(lines))
    te = top_edit(orig, lines, eol, value)
    if te is not None:
        edits.append(te)
    edits.append((offs[first], offs[last + 1], b""))
    rc = write_checked(path, orig, True, edits, eol)
    if rc:
        return rc
    out("#%d 삭제 — %s" % (args.number, os.path.basename(path)))
    out("아래 내용을 커밋 메시지의 \"왜\"에 옮기세요.")
    for c, _e in lines[i0:last + 1]:
        out(dec(c))
    out("다음 번호: %d" % value)
    return 0


def cmd_list(args, path):
    entries = []
    if os.path.isfile(path):
        try:
            with open(path, "rb") as f:
                entries = parse_entries(f.read().decode("utf-8", errors="replace"))
        except OSError:
            entries = []
    if not entries:
        out("열린 사고 없음")
        return 0
    old = sum(1 for e in entries if e["count"] is None)
    if args.full:
        blocks = ["\n".join([e["head"]] + e["body"]) for e in entries]
        out("\n\n".join(blocks))
        if old:
            out("")
    else:
        for e in entries:
            out("#%d %s — %s" % (e["num"], e["title"], "옛 양식" if e["count"] is None else "%d회" % e["count"]))
    if old:
        out("옛 양식 항목 %d건 — close로 지우세요" % old)
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", newline="\n")
        except (AttributeError, ValueError):
            pass
    av = list(sys.argv[1:] if argv is None else argv)
    i = 0
    while i < len(av):  # first positional word (skipping --file's value)
        if av[i] == "--file":
            i += 2
        elif av[i].startswith("-"):
            i += 1
        else:
            break
    word = av[i] if i < len(av) else None
    if word == "resolve":
        return fail("resolve는 없어졌습니다. 원인과 해결은 커밋 메시지에 씁니다(incidents 스킬 \"장치로 옮길 때\").")
    if word == "open":
        return fail("open은 list로 바뀌었습니다.")

    p = argparse.ArgumentParser(description="INCIDENTS.md 사고 대기열 도우미")
    p.add_argument("--file", default="INCIDENTS.md", help="대상 파일 (기본 INCIDENTS.md)")
    sub = p.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list", help="열린 항목을 한 줄씩 (--full은 전문)")
    ls.add_argument("--full", action="store_true")
    a = sub.add_parser("add", help="새 항목 추가 (stdin 또는 --title/--incident)")
    a.add_argument("--title")
    a.add_argument("--incident")
    a.add_argument("--date", help="YYYY-MM-DD (기본 오늘)")
    ag = sub.add_parser("again", help="같은 실수가 다시 남: 횟수 +1과 한 줄")
    ag.add_argument("number", type=int, help="사고 번호")
    ag.add_argument("--note", help="한 줄 (생략하면 stdin)")
    ag.add_argument("--date", help="YYYY-MM-DD (기본 오늘)")
    c = sub.add_parser("close", help="항목을 지우고 지운 내용을 보여 줌")
    c.add_argument("number", type=int, help="사고 번호")
    args = p.parse_args(av)
    path = args.file
    return {"list": cmd_list, "add": cmd_add, "again": cmd_again, "close": cmd_close}[args.cmd](args, path)


if __name__ == "__main__":
    sys.exit(main())
