#!/usr/bin/env python3
"""Tests for handoff.py. Run: python scripts/test-handoff.py

Prints "N passed, M failed"; exit code 1 on any failure. Dates are injected with --today.
"""
import os
import re
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "handoff.py")
TODAY = "2026-12-01"
RESULTS = []

NONE_SENTENCE = "아직 인수인계가 없다. 쓰는 때와 양식은 `handoff-writing` 스킬에 있다."
BODY = ["- **어디까지 왔는가**: 기획 끝, 구현 ①부터 남음", "- **다음 세션의 시작점**: 구현 ① 디스패치", "- **커밋 안 된 작업**: 없음"]


def run(path, args, today=TODAY):
    cmd = [sys.executable, SCRIPT] + args + ["--file", path]
    if today:
        cmd += ["--today", today]
    p = subprocess.run(cmd, capture_output=True)
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")


def build(eol, written="", read="", session="", body=None, final_eol=True, title="# 세션 인수인계"):
    lines = [title, "", "작성 시각:" + (" " + written if written else ""), "읽은 시각:" + (" " + read if read else ""),
             "쓴 세션:" + (" " + session if session else ""), ""] + (BODY if body is None else body)
    text = eol.join(lines) + (eol if final_eol else "")
    return text.encode("utf-8")


def wr(d, data, name="HANDOFF.md"):
    p = os.path.join(d, name)
    with open(p, "wb") as f:
        f.write(data)
    return p


def rd(path):
    with open(path, "rb") as f:
        return f.read()


def check(name, cond, detail=""):
    RESULTS.append(bool(cond))
    if not cond:
        print("FAIL: %s %s" % (name, detail))


def state_of(path):
    rc, o, _ = run(path, ["status"])
    first = o.splitlines()[0] if o.splitlines() else ""
    return rc, first


def outside_header_same(old, new, eol):
    """Every byte outside the three header lines is unchanged (same line count, other lines equal)."""
    a, b = old.splitlines(keepends=True), new.splitlines(keepends=True)
    if len(a) != len(b):
        return False
    return all(x == y for i, (x, y) in enumerate(zip(a, b)) if i not in (2, 3, 4))


def t_states():
    with tempfile.TemporaryDirectory() as d:
        check("absent", state_of(os.path.join(d, "none.md")) == (0, "상태: absent"))
        p = wr(d, "# 점검표\n\n- 하나\n".encode("utf-8"))
        check("old-format", state_of(p) == (0, "상태: old-format"), str(state_of(p)))
        p = wr(d, "# 세션 인수인계\n\n작성 시각:\n읽은 시각:\n".encode("utf-8"))
        check("header incomplete is old-format", state_of(p) == (0, "상태: old-format"))
        blank = "# 세션 인수인계\n\n작성 시각:\n읽은 시각:\n쓴 세션:\n\n%s\n" % NONE_SENTENCE
        check("none: blank form", state_of(wr(d, blank.encode("utf-8"))) == (0, "상태: none"))
        check("none: empty body", state_of(wr(d, build("\n", body=[]))) == (0, "상태: none"))
        check("none: whitespace-only body", state_of(wr(d, build("\n", body=["", "  ", ""]))) == (0, "상태: none"))
        stale = blank.replace("작성 시각:", "작성 시각: 2026-11-01").replace("읽은 시각:", "읽은 시각: 2026-11-02")
        check("none even with date cells set", state_of(wr(d, stale.encode("utf-8"))) == (0, "상태: none"))
        check("unstamped", state_of(wr(d, build("\n"))) == (0, "상태: unstamped"))
        check("unstamped even with read date", state_of(wr(d, build("\n", read="2026-11-02"))) == (0, "상태: unstamped"))
        check("unread", state_of(wr(d, build("\n", written="2026-11-26", session="9f0b4edb"))) == (0, "상태: unread"))
        check("read", state_of(wr(d, build("\n", written="2026-11-26", read="2026-11-27", session="9f0b4edb"))) == (0, "상태: read"))
        check("crlf read", state_of(wr(d, build("\r\n", written="2026-11-26", read="2026-11-27", session="9f0b4edb"))) == (0, "상태: read"))
        check("title may differ", state_of(wr(d, build("\n", written="2026-11-26", title="# 다른 제목"))) == (0, "상태: unread"))


def t_status_output():
    with tempfile.TemporaryDirectory() as d:
        p = wr(d, build("\n", written="2026-11-26", session="9f0b4edb"))
        rc, o, _ = run(p, ["status"])
        check("status lines", rc == 0 and o.splitlines() == ["상태: unread", "작성 시각: 2026-11-26", "읽은 시각:", "쓴 세션: 9f0b4edb", "줄 수: 9"], repr(o))
        check("status leaves file alone", rd(p) == build("\n", written="2026-11-26", session="9f0b4edb"))


def t_read():
    for eol, label in (("\n", "lf"), ("\r\n", "crlf")):
        with tempfile.TemporaryDirectory() as d:
            old = build(eol, written="2026-11-26", session="9f0b4edb")
            p = wr(d, old)
            rc, o, _ = run(p, ["read"])
            new = rd(p)
            lines = o.splitlines() or [""]
            check("read unread prints body " + label, rc == 0 and lines[:3] == BODY, repr(o))
            check("read unread last line " + label, lines[-1] == "읽은 시각을 찍었습니다(%s). 쓴 세션 9f0b4edb의 목록을 open_items의 adopt로 이어받고, 시작점과 조심할 것을 계획에 올리세요." % TODAY, repr(o))
            check("read unread stamps the read date " + label, ("\n읽은 시각: " + TODAY).encode("utf-8") in new.replace(b"\r\n", b"\n"), repr(new))
            check("read keeps other bytes " + label, outside_header_same(old, new, eol), repr(new))
            check("read keeps eol " + label, (b"\r\n" in new) == (eol == "\r\n") and (eol == "\r\n" or b"\r" not in new))
            check("state after read " + label, state_of(p) == (0, "상태: read"))
            before = rd(p)
            rc, o, _ = run(p, ["read"], today="2026-12-09")
            lines = o.splitlines() or [""]
            check("read of a read note " + label, rc == 0 and lines[:3] == BODY and rd(p) == before, repr(o))
            check("read of a read note last line " + label, lines[-1] == "이 쪽지는 %s에 이미 읽혔습니다(작성 시각 2026-11-26). 현재 진행과 비교해 사용자에게 알리세요." % TODAY, repr(o))


def t_read_other_states():
    with tempfile.TemporaryDirectory() as d:
        data = build("\n")
        p = wr(d, data)
        rc, o, _ = run(p, ["read"])
        lines = o.splitlines() or [""]
        check("read unstamped prints body, says no date, leaves file", rc == 0 and lines[:3] == BODY and "작성 시각이 없" in lines[-1] and rd(p) == data, repr(o))
        blank = ("# 세션 인수인계\n\n작성 시각:\n읽은 시각:\n쓴 세션:\n\n%s\n" % NONE_SENTENCE).encode("utf-8")
        p = wr(d, blank)
        rc, o, _ = run(p, ["read"])
        check("read none", rc == 0 and o.splitlines() == ["읽을 인수인계가 없습니다"] and rd(p) == blank, repr(o))
        rc, o, _ = run(os.path.join(d, "nope.md"), ["read"])
        check("read absent", rc == 0 and o.splitlines() == ["읽을 인수인계가 없습니다"], repr(o))
        old = "# 점검표\n\n- 하나\n".encode("utf-8")
        p = wr(d, old)
        rc, o, _ = run(p, ["read"])
        check("read old-format", rc == 0 and len(o.splitlines()) == 1 and "옛 형식" in o and rd(p) == old, repr(o))


def t_written():
    for eol, label in (("\n", "lf"), ("\r\n", "crlf")):
        with tempfile.TemporaryDirectory() as d:
            old = build(eol, written="2026-11-01", read="2026-11-02", session="aaaaaaaa")
            p = wr(d, old)
            rc, o, _ = run(p, ["written", "--session", "9f0b4edb"])
            new = rd(p)
            check("written ok " + label, rc == 0 and len(o.splitlines()) == 1, repr(o))
            check("written sets the three cells " + label,
                  new.replace(b"\r\n", b"\n").split(b"\n")[2:5] == [("작성 시각: " + TODAY).encode(), "읽은 시각:".encode(), "쓴 세션: 9f0b4edb".encode()], repr(new))
            check("written keeps other bytes " + label, outside_header_same(old, new, eol), repr(new))
            check("written state is unread " + label, state_of(p) == (0, "상태: unread"))
            check("written keeps eol " + label, (b"\r\n" in new) == (eol == "\r\n") and (eol == "\r\n" or b"\r" not in new))
    with tempfile.TemporaryDirectory() as d:
        p = wr(d, build("\n"))
        rc, o, _ = run(p, ["written", "--session", "9f0b4edb"])
        check("written from unstamped", rc == 0 and state_of(p) == (0, "상태: unread"), o)
    with tempfile.TemporaryDirectory() as d:
        blank = ("# 세션 인수인계\n\n작성 시각:\n읽은 시각:\n쓴 세션:\n\n%s\n" % NONE_SENTENCE).encode("utf-8")
        p = wr(d, blank)
        rc, o, e = run(p, ["written", "--session", "9f0b4edb"])
        check("written refuses none", rc == 1 and rd(p) == blank and len((o + e).strip().splitlines()) == 1, repr(o + e))
        data = build("\n", written="2026-11-26", session="9f0b4edb")
        p = wr(d, data)
        for bad in ("9f0b4ed", "9f0b4edbb", "zzzzzzzz", "9F0B4EDG", ""):
            rc, o, e = run(p, ["written", "--session", bad])
            check("written refuses session %r" % bad, rc == 1 and rd(p) == data and len((o + e).strip().splitlines()) == 1, repr(o + e))
        rc, o, e = run(p, ["written"])
        check("written needs --session", rc != 0 and rd(p) == data)
        rc, o, e = run(os.path.join(d, "nope.md"), ["written", "--session", "9f0b4edb"])
        check("written refuses absent", rc == 1 and len((o + e).strip().splitlines()) == 1, repr(o + e))
        old = "# 점검표\n\n- 하나\n".encode("utf-8")
        p = wr(d, old)
        rc, o, e = run(p, ["written", "--session", "9f0b4edb"])
        check("written refuses old-format", rc == 1 and rd(p) == old, repr(o + e))


def t_no_trailing_newline():
    for eol, label in (("\r\n", "crlf"), ("\n", "lf")):
        with tempfile.TemporaryDirectory() as d:
            old = build(eol, written="2026-11-26", session="9f0b4edb", final_eol=False)
            p = wr(d, old)
            rc, o, _ = run(p, ["read"])
            new = rd(p)
            check("no final newline kept (read) " + label, rc == 0 and not new.endswith(b"\n") and outside_header_same(old, new, eol), repr(new))
            rc, _, _ = run(p, ["written", "--session", "abcdef01"])
            new2 = rd(p)
            check("no final newline kept (written) " + label, rc == 0 and not new2.endswith(b"\n") and outside_header_same(old, new2, eol), repr(new2))


def t_mixed_eol():
    with tempfile.TemporaryDirectory() as d:
        old = b"# \xec\x84\xb8\xec\x85\x98\r\n\r\n\xec\x9e\x91\xec\x84\xb1 \xeb\x82\xa0\xec\xa7\x9c: 2026-11-26\n\xec\x9d\xbd\xec\x9d\x80 \xeb\x82\xa0\xec\xa7\x9c:\r\n\xec\x93\xb4 \xec\x84\xb8\xec\x85\x98: 9f0b4edb\n\n- \xeb\xb3\xb8\xeb\xac\xb8\r\n"
        p = wr(d, old)
        rc, _, _ = run(p, ["read"])
        new = rd(p)
        check("mixed eol: each header line keeps its own", rc == 0 and new == old.replace("읽은 날짜:\r\n".encode(), ("읽은 시각: " + TODAY + "\r\n").encode()), repr(new))


def t_today():
    with tempfile.TemporaryDirectory() as d:
        data = build("\n", written="2026-11-26", session="9f0b4edb")
        p = wr(d, data)
        rc, o, e = run(p, ["read"], today="12/01/2026")
        check("bad --today refused", rc == 1 and rd(p) == data and len((o + e).strip().splitlines()) == 1, repr(o + e))
        rc, _, _ = run(p, ["read"], today="2027-01-05")
        check("--today is used", rc == 0 and b"2027-01-05" in rd(p))
        # without --today the real date is used: only its shape is asserted
        p = wr(d, data)
        rc, _, _ = run(p, ["read"], today=None)
        stamped = [l for l in rd(p).decode("utf-8").splitlines() if l.startswith("읽은 시각: ")]
        check("default today has date shape", rc == 0 and len(stamped) == 1 and len(stamped[0].split()[-2]) == 10, str(stamped))


STAMP_RE = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
TS = "2027-02-03 04:05:06"


def cell_of(path, label):
    lines = [l for l in rd(path).decode("utf-8").splitlines() if l.startswith(label + ": ")]
    return lines[0].split(": ", 1)[1] if lines else ""


def t_time():
    # a date-only injection keeps stamping the date only (the tests above rely on it); a time injection is stamped as given
    for eol, label in (("\n", "lf"), ("\r\n", "crlf")):
        with tempfile.TemporaryDirectory() as d:
            old = build(eol, written="2026-11-01", read="2026-11-02", session="aaaaaaaa")
            p = wr(d, old)
            rc, o, _ = run(p, ["written", "--session", "9f0b4edb"], today=TS)
            new = rd(p)
            check("time: written stamps the injected time " + label, rc == 0 and ("작성 시각 %s," % TS) in o
                  and new.replace(b"\r\n", b"\n").split(b"\n")[2:5] == [("작성 시각: " + TS).encode(), "읽은 시각:".encode(), "쓴 세션: 9f0b4edb".encode()], repr(new))
            check("time: written keeps other bytes and eol " + label, outside_header_same(old, new, eol) and (b"\r\n" in new) == (eol == "\r\n"), repr(new))
            written_bytes = new
            rc, o, _ = run(p, ["read"], today="2027-02-04 23:59:58")
            new = rd(p)
            check("time: read stamps the injected time " + label, rc == 0 and "읽은 시각을 찍었습니다(2027-02-04 23:59:58)." in o
                  and "\n읽은 시각: 2027-02-04 23:59:58".encode() in new.replace(b"\r\n", b"\n") and outside_header_same(written_bytes, new, eol)
                  and (b"\r\n" in new) == (eol == "\r\n"), repr((o, new)))
            rc, o, _ = run(p, ["status"])
            check("time: status shows the values as they are " + label,
                  o.splitlines()[:4] == ["상태: read", "작성 시각: " + TS, "읽은 시각: 2027-02-04 23:59:58", "쓴 세션: 9f0b4edb"], repr(o))
            rc, o, _ = run(p, ["read"], today="2030-01-01")
            check("time: read of a read note shows the time " + label,
                  o.splitlines()[-1] == "이 쪽지는 2027-02-04 23:59:58에 이미 읽혔습니다(작성 시각 %s). 현재 진행과 비교해 사용자에게 알리세요." % TS, repr(o))
    with tempfile.TemporaryDirectory() as d:
        p = wr(d, build("\n", written="2026-11-26", session="9f0b4edb"))
        run(p, ["read"], today="2027-01-05")
        check("time: date-only injection stamps the date only", "\n읽은 시각: 2027-01-05\n".encode() in rd(p), repr(rd(p)))
        p = wr(d, build("\n", session="9f0b4edb"))
        run(p, ["written", "--session", "9f0b4edb"], today="2027-01-05")
        check("time: date-only written injection stamps the date only", cell_of(p, "작성 시각") == "2027-01-05", repr(rd(p)))
        # both formats are read the same way, also mixed
        for w, r_, want, label in (("2026-11-26", "", "unread", "date-only written"), ("2026-11-26", "2026-11-27", "read", "date-only both"),
                                   (TS, "", "unread", "timed written"), (TS, TS, "read", "timed both"),
                                   ("2026-11-26", TS, "read", "date-only written, timed read"), (TS, "2026-11-27", "read", "timed written, date-only read")):
            check("time: state %s" % label, state_of(wr(d, build("\n", written=w, read=r_, session="9f0b4edb"))) == (0, "상태: " + want))
        p = wr(d, build("\n", written="2026-11-26", session="9f0b4edb"))
        rc, _, _ = run(p, ["read"], today=TS)
        rc2, o, _ = run(p, ["status"])
        check("time: date-only written note read with a time", rc == 0 and rc2 == 0 and o.splitlines()[1:3] == ["작성 시각: 2026-11-26", "읽은 시각: " + TS], repr(o))
        data = build("\n", written="2026-11-26", session="9f0b4edb")
        p = wr(d, data)
        for bad in ("2027-02-03 25:00:00", "2027-02-03 04:05", "2027-02-03T04:05:06", "2027-02-03  04:05:06", "2027-02-30 04:05:06", "2027-02-03 04:60:00", "2027-02-03 "):
            rc, o, e = run(p, ["read"], today=bad)
            check("time: bad --today refused %r" % bad, rc == 1 and rd(p) == data and len((o + e).strip().splitlines()) == 1, repr(o + e))
        # no injection: the real time; only its shape is asserted
        p = wr(d, data)
        rc, _, _ = run(p, ["read"], today=None)
        check("time: no injection stamps a time (read)", rc == 0 and STAMP_RE.fullmatch(cell_of(p, "읽은 시각")) is not None, repr(cell_of(p, "읽은 시각")))
        rc, _, _ = run(p, ["written", "--session", "9f0b4edb"], today=None)
        check("time: no injection stamps a time (written)", rc == 0 and STAMP_RE.fullmatch(cell_of(p, "작성 시각")) is not None, repr(cell_of(p, "작성 시각")))


def old_names(data, which=("작성", "읽은")):
    """The same note with the old cell names (날짜 instead of 시각) for the given cells."""
    for w in which:
        data = data.replace((w + " 시각:").encode(), (w + " 날짜:").encode())
    return data


def t_names():
    # old cell names (작성 날짜 / 읽은 날짜) are still read; a stamped line gets the new name, an untouched line stays as it is
    for eol, label in (("\n", "lf"), ("\r\n", "crlf")):
        with tempfile.TemporaryDirectory() as d:
            for w, r_, want in (("2026-11-26", "", "unread"), ("2026-11-26", "2026-11-27", "read"), ("", "", "unstamped"), (TS, TS, "read")):
                data = old_names(build(eol, written=w, read=r_, session="9f0b4edb"))
                check("names: old-name note state %s/%s %s" % (w, r_, label), state_of(wr(d, data)) == (0, "상태: " + want))
            blank = ("# 세션 인수인계\n\n작성 날짜:\n읽은 날짜:\n쓴 세션:\n\n%s\n" % NONE_SENTENCE).encode("utf-8")
            check("names: old-name blank form is none", state_of(wr(d, blank)) == (0, "상태: none"))
            old = old_names(build(eol, written="2026-11-26", session="9f0b4edb"))
            p = wr(d, old)
            rc, o, _ = run(p, ["status"])
            check("names: status shows the new names " + label, o.splitlines()[:4] == ["상태: unread", "작성 시각: 2026-11-26", "읽은 시각:", "쓴 세션: 9f0b4edb"], repr(o))
            check("names: status leaves the file alone " + label, rd(p) == old)
            rc, o, _ = run(p, ["read"], today=TS)
            new = rd(p)
            check("names: read renames only the read line " + label,
                  rc == 0 and new == old.replace("읽은 날짜:".encode(), ("읽은 시각: " + TS).encode()) and "작성 날짜: 2026-11-26".encode() in new, repr(new))
            old = old_names(build(eol, written="2026-11-01", read="2026-11-02", session="aaaaaaaa"))
            p = wr(d, old)
            rc, _, _ = run(p, ["written", "--session", "9f0b4edb"], today=TS)
            new = rd(p)
            check("names: written renames both cell lines " + label,
                  rc == 0 and new.replace(b"\r\n", b"\n").split(b"\n")[2:5] == [("작성 시각: " + TS).encode(), "읽은 시각:".encode(), "쓴 세션: 9f0b4edb".encode()]
                  and outside_header_same(old, new, eol), repr(new))
            # mixed: new name on one line, old name on the other
            for which, kept in ((("작성",), "읽은 시각:"), (("읽은",), "작성 시각: 2026-11-26")):
                old = old_names(build(eol, written="2026-11-26", session="9f0b4edb"), which)
                p = wr(d, old)
                check("names: mixed names state %s %s" % (which, label), state_of(p) == (0, "상태: unread"))
                rc, _, _ = run(p, ["read"], today=TS)
                new = rd(p)
                check("names: mixed names read stamps the read line %s %s" % (which, label),
                      rc == 0 and ("\n읽은 시각: " + TS).encode() in new.replace(b"\r\n", b"\n") and kept.encode() in new and outside_header_same(old, new, eol)
                      and state_of(p) == (0, "상태: read"), repr(new))
            # a read note's lines are not rewritten when nothing is stamped
            old = old_names(build(eol, written="2026-11-26", read="2026-11-27", session="9f0b4edb"))
            p = wr(d, old)
            run(p, ["read"], today=TS)
            check("names: a read note is left alone " + label, rd(p) == old)


def t_line_count():
    with tempfile.TemporaryDirectory() as d:
        p = wr(d, build("\n", written="2026-11-26", session="9f0b4edb", body=["- 줄"] * 30))
        rc, o, _ = run(p, ["status"])
        check("status line count", rc == 0 and "줄 수: 36" in o.splitlines(), repr(o))


def main():
    t_states()
    t_status_output()
    t_read()
    t_read_other_states()
    t_written()
    t_no_trailing_newline()
    t_mixed_eol()
    t_today()
    t_time()
    t_names()
    t_line_count()
    print("%d passed, %d failed" % (sum(RESULTS), len(RESULTS) - sum(RESULTS)))
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
