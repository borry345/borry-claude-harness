#!/usr/bin/env python3
"""Tests for handoff.py. Run: python scripts/test-handoff.py

Prints "N passed, M failed"; exit code 1 on any failure. Dates are injected with --today.
"""
import contextlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "handoff.py")
TODAY = "2026-12-01"
BASE = "0123456789abcdef0123456789abcdef01234567"
RESULTS = []

NONE_SENTENCE = "아직 인수인계가 없다. 쓰는 때와 양식은 `handoff-writing` 스킬에 있다."
BLANK_FORM = "# 세션 인수인계\n\n작성 시각:\n쓴 세션:\n기준 커밋:\n\n" + NONE_SENTENCE + "\n"
BODY = ["- **어디까지 왔는가**: 기획 끝, 구현 ①부터 남음", "- **다음 세션의 시작점**: 구현 ① 디스패치", "- **커밋 안 된 작업**: 없음"]


def run(path, args, today=TODAY):
    cmd = [sys.executable, SCRIPT] + args + ["--file", path]
    if today:
        cmd += ["--today", today]
    p = subprocess.run(cmd, capture_output=True)
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")


def build(eol, written="", session="", base="", body=None, final_eol=True, title="# 세션 인수인계", legacy=False, read=""):
    """A note in the current layout (written / session / base); legacy=True gives the older three cells (written / read / session)."""
    if legacy:
        cells = ["작성 시각:" + (" " + written if written else ""), "읽은 시각:" + (" " + read if read else ""), "쓴 세션:" + (" " + session if session else "")]
    else:
        cells = ["작성 시각:" + (" " + written if written else ""), "쓴 세션:" + (" " + session if session else ""), "기준 커밋:" + (" " + base if base else "")]
    lines = [title, ""] + cells + [""] + (BODY if body is None else body)
    text = eol.join(lines) + (eol if final_eol else "")
    return text.encode("utf-8")


def blank(eol="\n", final_eol=True):
    return build(eol, body=[NONE_SENTENCE], final_eol=final_eol)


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


def load_module():
    spec = importlib.util.spec_from_file_location("handoff_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(d, *args):
    p = subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"] + list(args),
                       capture_output=True, encoding="utf-8", errors="replace")
    return p.stdout.strip()


def make_repo(d, commits=1):
    git(d, "init", "-q")
    for k in range(commits):
        git(d, "commit", "-q", "--allow-empty", "-m", "c%d" % k)
    return git(d, "rev-parse", "HEAD")


def t_states():
    with tempfile.TemporaryDirectory() as d:
        check("absent", state_of(os.path.join(d, "none.md")) == (0, "상태: absent"))
        p = wr(d, "# 점검표\n\n- 하나\n".encode("utf-8"))
        check("old-format", state_of(p) == (0, "상태: old-format"), str(state_of(p)))
        p = wr(d, "# 세션 인수인계\n\n작성 시각:\n쓴 세션:\n".encode("utf-8"))
        check("header incomplete is old-format", state_of(p) == (0, "상태: old-format"))
        p = wr(d, "# 세션 인수인계\n\n작성 시각:\n쓴 세션:\n읽은 시각:\n\n- 본문\n".encode("utf-8"))
        check("header in a wrong order is old-format", state_of(p) == (0, "상태: old-format"))
        check("none: blank form", state_of(wr(d, blank())) == (0, "상태: none"))
        check("none: empty body", state_of(wr(d, build("\n", body=[]))) == (0, "상태: none"))
        check("none: whitespace-only body", state_of(wr(d, build("\n", body=["", "  ", ""]))) == (0, "상태: none"))
        stale = build("\n", written="2026-11-01", session="9f0b4edb", base=BASE, body=[NONE_SENTENCE])
        check("none even with cells set", state_of(wr(d, stale)) == (0, "상태: none"))
        check("unstamped", state_of(wr(d, build("\n"))) == (0, "상태: unstamped"))
        check("noted", state_of(wr(d, build("\n", written="2026-11-26", session="9f0b4edb", base=BASE))) == (0, "상태: noted"))
        check("noted without a base commit", state_of(wr(d, build("\n", written="2026-11-26", session="9f0b4edb"))) == (0, "상태: noted"))
        check("crlf noted", state_of(wr(d, build("\r\n", written="2026-11-26", session="9f0b4edb", base=BASE))) == (0, "상태: noted"))
        check("title may differ", state_of(wr(d, build("\n", written="2026-11-26", title="# 다른 제목"))) == (0, "상태: noted"))
        check("older three-cell note is read as noted",
              state_of(wr(d, build("\n", written="2026-11-26", read="2026-11-27", session="9f0b4edb", legacy=True))) == (0, "상태: noted"))
        check("older three-cell note without a read date is noted",
              state_of(wr(d, build("\n", written="2026-11-26", session="9f0b4edb", legacy=True))) == (0, "상태: noted"))
        check("older three-cell blank form is none", state_of(wr(d, build("\n", body=[NONE_SENTENCE], legacy=True))) == (0, "상태: none"))
        check("older three-cell unstamped", state_of(wr(d, build("\n", read="2026-11-02", legacy=True))) == (0, "상태: unstamped"))


def t_status_output():
    with tempfile.TemporaryDirectory() as d:
        data = build("\n", written="2026-11-26", session="9f0b4edb", base=BASE)
        p = wr(d, data)
        rc, o, _ = run(p, ["status"])
        check("status lines", rc == 0 and o.splitlines() == ["상태: noted", "작성 시각: 2026-11-26", "쓴 세션: 9f0b4edb", "기준 커밋: " + BASE, "줄 수: 9"], repr(o))
        check("status leaves file alone", rd(p) == data)
        old = build("\n", written="2026-11-26", read="2026-11-27", session="9f0b4edb", legacy=True)
        p = wr(d, old)
        rc, o, _ = run(p, ["status"])
        check("status of an older note drops the read date",
              rc == 0 and o.splitlines() == ["상태: noted", "작성 시각: 2026-11-26", "쓴 세션: 9f0b4edb", "기준 커밋:", "줄 수: 9"], repr(o))
        rc, o, e = run(p, ["read"])
        check("read command is gone", rc != 0 and rd(p) == old)


def t_written():
    for eol, label in (("\n", "lf"), ("\r\n", "crlf")):
        with tempfile.TemporaryDirectory() as d:
            old = build(eol, written="2026-11-01", session="aaaaaaaa", base="a" * 40)
            p = wr(d, old)
            rc, o, _ = run(p, ["written", "--session", "9f0b4edb"])
            new = rd(p)
            check("written ok (no repository) " + label, rc == 0 and len(o.splitlines()) == 2 and "기준 커밋을 찍지 못했습니다" in o, repr(o))
            check("written sets the cells, the base stays empty without git " + label,
                  new.replace(b"\r\n", b"\n").split(b"\n")[2:5] == [("작성 시각: " + TODAY).encode(), "쓴 세션: 9f0b4edb".encode(), "기준 커밋:".encode()], repr(new))
            check("written keeps other bytes " + label, outside_header_same(old, new, eol), repr(new))
            check("written state is noted " + label, state_of(p) == (0, "상태: noted"))
            check("written keeps eol " + label, (b"\r\n" in new) == (eol == "\r\n") and (eol == "\r\n" or b"\r" not in new))
    with tempfile.TemporaryDirectory() as d:
        head = make_repo(d)
        old = build("\n", written="2026-11-01", session="aaaaaaaa")
        p = wr(d, old)
        rc, o, _ = run(p, ["written", "--session", "9f0b4edb"])
        check("written stamps HEAD as the base commit", rc == 0 and len(head) == 40 and len(o.splitlines()) == 1 and head in o
              and rd(p).split(b"\n")[4] == ("기준 커밋: " + head).encode(), repr((o, rd(p))))
        check("written in a repository: other bytes kept", outside_header_same(old, rd(p), "\n"))
    with tempfile.TemporaryDirectory() as d:
        git(d, "init", "-q")
        p = wr(d, build("\n"))
        rc, o, _ = run(p, ["written", "--session", "9f0b4edb"])
        check("written in a repository without commits leaves the base empty",
              rc == 0 and "기준 커밋을 찍지 못했습니다" in o and rd(p).split(b"\n")[4] == "기준 커밋:".encode(), repr((o, rd(p))))
    with tempfile.TemporaryDirectory() as d:
        old = build("\n", written="2026-11-01", read="2026-11-02", session="aaaaaaaa", legacy=True)
        p = wr(d, old)
        rc, _, _ = run(p, ["written", "--session", "9f0b4edb"])
        new = rd(p)
        check("written rewrites an older three-cell note with the new names",
              rc == 0 and new.split(b"\n")[2:5] == [("작성 시각: " + TODAY).encode(), "쓴 세션: 9f0b4edb".encode(), "기준 커밋:".encode()]
              and outside_header_same(old, new, "\n") and state_of(p) == (0, "상태: noted"), repr(new))
    with tempfile.TemporaryDirectory() as d:
        p = wr(d, build("\n"))
        rc, o, _ = run(p, ["written", "--session", "9f0b4edb"])
        check("written from unstamped", rc == 0 and state_of(p) == (0, "상태: noted"), o)
    with tempfile.TemporaryDirectory() as d:
        data = blank()
        p = wr(d, data)
        rc, o, e = run(p, ["written", "--session", "9f0b4edb"])
        check("written refuses none", rc == 1 and rd(p) == data and len((o + e).strip().splitlines()) == 1, repr(o + e))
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
            rc, _, _ = run(p, ["written", "--session", "abcdef01"])
            new = rd(p)
            check("no final newline kept (written) " + label, rc == 0 and not new.endswith(b"\n") and outside_header_same(old, new, eol), repr(new))


def t_mixed_eol():
    with tempfile.TemporaryDirectory() as d:
        old = "# 세션\r\n\r\n작성 시각: 2026-11-26\n쓴 세션: aaaaaaaa\r\n기준 커밋:\n\n- 본문\r\n".encode("utf-8")
        p = wr(d, old)
        rc, _, _ = run(p, ["written", "--session", "9f0b4edb"])
        new = rd(p)
        want = ("# 세션\r\n\r\n작성 시각: %s\n쓴 세션: 9f0b4edb\r\n기준 커밋:\n\n- 본문\r\n" % TODAY).encode("utf-8")
        check("mixed eol: each header line keeps its own", rc == 0 and new == want, repr(new))


def t_today():
    with tempfile.TemporaryDirectory() as d:
        data = build("\n", written="2026-11-26", session="9f0b4edb")
        p = wr(d, data)
        rc, o, e = run(p, ["written", "--session", "9f0b4edb"], today="12/01/2026")
        check("bad --today refused", rc == 1 and rd(p) == data and len((o + e).strip().splitlines()) == 1, repr(o + e))
        rc, _, _ = run(p, ["written", "--session", "9f0b4edb"], today="2027-01-05")
        check("--today is used", rc == 0 and b"2027-01-05" in rd(p))


STAMP_RE = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
TS = "2027-02-03 04:05:06"


def cell_of(path, label):
    lines = [l for l in rd(path).decode("utf-8").splitlines() if l.startswith(label + ": ")]
    return lines[0].split(": ", 1)[1] if lines else ""


def t_time():
    # a date-only injection stamps the date only; a time injection is stamped as given
    for eol, label in (("\n", "lf"), ("\r\n", "crlf")):
        with tempfile.TemporaryDirectory() as d:
            old = build(eol, written="2026-11-01", session="aaaaaaaa")
            p = wr(d, old)
            rc, o, _ = run(p, ["written", "--session", "9f0b4edb"], today=TS)
            new = rd(p)
            check("time: written stamps the injected time " + label, rc == 0 and ("작성 시각 %s," % TS) in o
                  and new.replace(b"\r\n", b"\n").split(b"\n")[2:4] == [("작성 시각: " + TS).encode(), "쓴 세션: 9f0b4edb".encode()], repr(new))
            check("time: written keeps other bytes and eol " + label, outside_header_same(old, new, eol) and (b"\r\n" in new) == (eol == "\r\n"), repr(new))
            rc, o, _ = run(p, ["status"])
            check("time: status shows the values as they are " + label, o.splitlines()[:3] == ["상태: noted", "작성 시각: " + TS, "쓴 세션: 9f0b4edb"], repr(o))
    with tempfile.TemporaryDirectory() as d:
        p = wr(d, build("\n", session="9f0b4edb"))
        run(p, ["written", "--session", "9f0b4edb"], today="2027-01-05")
        check("time: date-only written injection stamps the date only", cell_of(p, "작성 시각") == "2027-01-05", repr(rd(p)))
        for w, label in (("2026-11-26", "date-only"), (TS, "timed")):
            check("time: state %s" % label, state_of(wr(d, build("\n", written=w, session="9f0b4edb"))) == (0, "상태: noted"))
        data = build("\n", written="2026-11-26", session="9f0b4edb")
        p = wr(d, data)
        for bad in ("2027-02-03 25:00:00", "2027-02-03 04:05", "2027-02-03T04:05:06", "2027-02-03  04:05:06", "2027-02-30 04:05:06", "2027-02-03 04:60:00", "2027-02-03 "):
            rc, o, e = run(p, ["written", "--session", "9f0b4edb"], today=bad)
            check("time: bad --today refused %r" % bad, rc == 1 and rd(p) == data and len((o + e).strip().splitlines()) == 1, repr(o + e))
        rc, _, _ = run(p, ["written", "--session", "9f0b4edb"], today=None)
        check("time: no injection stamps a time", rc == 0 and STAMP_RE.fullmatch(cell_of(p, "작성 시각")) is not None, repr(cell_of(p, "작성 시각")))


def old_names(data):
    """The same note with the oldest cell names (날짜 instead of 시각) on the written and read lines."""
    return data.replace("작성 시각:".encode(), "작성 날짜:".encode()).replace("읽은 시각:".encode(), "읽은 날짜:".encode())


def t_names():
    # the oldest names (작성 날짜 / 읽은 날짜) are still read; a stamp rewrites the three lines with the current names
    for eol, label in (("\n", "lf"), ("\r\n", "crlf")):
        with tempfile.TemporaryDirectory() as d:
            for w, want in (("2026-11-26", "noted"), ("", "unstamped"), (TS, "noted")):
                data = old_names(build(eol, written=w, read="2026-11-27", session="9f0b4edb", legacy=True))
                check("names: old-name note state %s %s" % (w, label), state_of(wr(d, data)) == (0, "상태: " + want))
            check("names: old-name blank form is none", state_of(wr(d, old_names(build(eol, body=[NONE_SENTENCE], legacy=True)))) == (0, "상태: none"))
            old = old_names(build(eol, written="2026-11-26", read="2026-11-27", session="9f0b4edb", legacy=True))
            p = wr(d, old)
            rc, o, _ = run(p, ["status"])
            check("names: status shows the new names " + label, o.splitlines()[:4] == ["상태: noted", "작성 시각: 2026-11-26", "쓴 세션: 9f0b4edb", "기준 커밋:"], repr(o))
            check("names: status leaves the file alone " + label, rd(p) == old)
            rc, _, _ = run(p, ["written", "--session", "9f0b4edb"], today=TS)
            new = rd(p)
            check("names: written renames the cell lines " + label,
                  rc == 0 and new.replace(b"\r\n", b"\n").split(b"\n")[2:5] == [("작성 시각: " + TS).encode(), "쓴 세션: 9f0b4edb".encode(), "기준 커밋:".encode()]
                  and outside_header_same(old, new, eol), repr(new))


def t_line_count():
    with tempfile.TemporaryDirectory() as d:
        p = wr(d, build("\n", written="2026-11-26", session="9f0b4edb", body=["- 줄"] * 30))
        rc, o, _ = run(p, ["status"])
        check("status line count", rc == 0 and "줄 수: 36" in o.splitlines(), repr(o))


def t_commits():
    module = load_module()
    with tempfile.TemporaryDirectory() as d:
        make_repo(d, commits=3)
        git(d, "commit", "-q", "--allow-empty", "-m", "c3")
        git(d, "commit", "-q", "--allow-empty", "-m", "c4")
        mid = git(d, "rev-parse", "HEAD~2")
        check("commits: base is HEAD -> 0", module.commits_since(d, git(d, "rev-parse", "HEAD"), "2026-11-01") == (0, ""))
        check("commits: two commits after the base", module.commits_since(d, mid, "2026-11-01") == (2, ""))
        check("commits: a short base hash works", module.commits_since(d, mid[:8], "") == (2, ""))
        check("commits: a base that is not in the repository", module.commits_since(d, BASE, "2026-11-01") == (None, "base"))
        check("commits: a base that is not a hash", module.commits_since(d, "--all", "2026-11-01") == (None, "base"))
        side = git(d, "commit-tree", "-m", "side", git(d, "rev-parse", "HEAD^{tree}"))
        check("commits: a base that is not an ancestor of HEAD", len(side) == 40 and module.commits_since(d, side, "2026-11-01") == (None, "base"), side)
        result = module.commits_since(d, "", "2000-01-01")
        check("commits: no base falls back to the written time", result == (5, ""), str(result))
        check("commits: a written time in the future counts none", module.commits_since(d, "", "2099-01-01 00:00:00") == (0, ""))
        check("commits: neither base nor written time", module.commits_since(d, "", "") == (None, "base"))
    with tempfile.TemporaryDirectory() as d:
        check("commits: not a repository", module.commits_since(d, BASE, "2026-11-01") == (None, "git"))
        make_repo(d, commits=0)
        check("commits: no commit yet", module.commits_since(d, BASE, "2026-11-01") == (None, "git"))
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as empty:
        make_repo(d)
        saved = os.environ["PATH"]
        os.environ["PATH"] = empty
        try:
            result = module.commits_since(d, BASE, "2026-11-01")
        finally:
            os.environ["PATH"] = saved
        check("commits: git cannot be started", result == (None, "git"), str(result))
        check("commits: a time limit that is hit", module.commits_since(d, BASE, "2026-11-01", timeout=0.0001) == (None, "git"))


def t_clear():
    for eol, label in (("\n", "lf"), ("\r\n", "crlf")):
        with tempfile.TemporaryDirectory() as d:
            p = wr(d, build(eol, written="2026-11-26", session="9f0b4edb", base=BASE))
            rc, o, _ = run(p, ["clear"])
            check("clear ok " + label, rc == 0 and len(o.splitlines()) == 1, repr(o))
            check("clear gives the blank form byte for byte " + label, rd(p) == blank(eol), repr(rd(p)))
            check("clear: state none, cells empty " + label,
                  state_of(p) == (0, "상태: none") and run(p, ["status"])[1].splitlines()[1:4] == ["작성 시각:", "쓴 세션:", "기준 커밋:"])
            before = rd(p)
            rc, o, _ = run(p, ["clear"])
            check("clear of a blank note writes nothing " + label, rc == 0 and rd(p) == before and "이미 비어 있습니다" in o and len(o.splitlines()) == 1, repr(o))
    for eol, label in (("\n", "lf"), ("\r\n", "crlf")):
        with tempfile.TemporaryDirectory() as d:
            p = wr(d, build(eol, written="2026-11-26", session="9f0b4edb", base=BASE, final_eol=False))
            rc, _, _ = run(p, ["clear"])
            check("clear keeps a missing final newline " + label, rc == 0 and rd(p) == blank(eol, final_eol=False), repr(rd(p)))
    with tempfile.TemporaryDirectory() as d:
        p = wr(d, "# 제목\r\n\r\n메모\n\n작성 시각: 2026-11-26\n쓴 세션: 9f0b4edb\r\n기준 커밋: abc1234\n\r\n- 본문\r\n- 둘째\r\n\r\n".encode("utf-8"))
        rc, _, _ = run(p, ["clear"])
        want = ("# 제목\r\n\r\n메모\n\n작성 시각:\n쓴 세션:\r\n기준 커밋:\n\r\n" + NONE_SENTENCE + "\r\n").encode("utf-8")
        check("clear keeps lines before the header, each header ending and the gap", rc == 0 and rd(p) == want, repr(rd(p)))
    with tempfile.TemporaryDirectory() as d:
        p = wr(d, "# 세션\n\n작성 시각: 2026-11-26\n쓴 세션: 9f0b4edb\n기준 커밋: abc1234".encode("utf-8"))
        rc, _, _ = run(p, ["clear"])
        check("clear of a note with no body", rc == 0 and rd(p) == ("# 세션\n\n작성 시각:\n쓴 세션:\n기준 커밋:\n\n" + NONE_SENTENCE + "\n").encode("utf-8"), repr(rd(p)))
        p = wr(d, build("\n", written="2026-11-01", session="9f0b4edb", base=BASE, body=[NONE_SENTENCE]))
        rc, _, _ = run(p, ["clear"])
        check("clear empties stale cells on a blank body", rc == 0 and rd(p) == blank(), repr(rd(p)))
        p = wr(d, build("\n", written="2026-11-01", read="2026-11-02", session="9f0b4edb", legacy=True))
        rc, _, _ = run(p, ["clear"])
        check("clear turns an older three-cell note into the blank form", rc == 0 and rd(p) == blank(), repr(rd(p)))
        p = wr(d, build("\n", body=[NONE_SENTENCE], legacy=True))
        rc, _, _ = run(p, ["clear"])
        check("clear turns an older blank form into the new blank form", rc == 0 and rd(p) == blank(), repr(rd(p)))
        old = "# 점검표\n\n- 하나\n".encode("utf-8")
        p = wr(d, old)
        rc, o, e = run(p, ["clear"])
        OLD_MSG = "옛 형식이던 파일을 새 빈 양식으로 바꿨습니다(옛 내용은 지워졌습니다) — HANDOFF.md"
        form = BLANK_FORM.encode("utf-8")
        for label, data, expected in (
            ("LF", old, form),
            ("CRLF", old.replace(b"\n", b"\r\n"), form.replace(b"\n", b"\r\n")),
            ("empty", b"", form),
            ("header-incomplete", "# 세션 인수인계\n\n작성 시각:\n쓴 세션:\n".encode("utf-8"), form),
            ("header-misordered", "# 세션 인수인계\n\n작성 시각:\n기준 커밋:\n쓴 세션:\n\n본문\n".encode("utf-8"), form),
        ):
            p = wr(d, data)
            rc, o, e = run(p, ["clear"])
            check("clear overwrites old-format (%s)" % label, rc == 0 and rd(p) == expected, repr((rc, rd(p))))
            check("clear old-format (%s): exactly the one line" % label, o.splitlines() == [OLD_MSG] and e == "", repr((o, e)))
            note = load_module().parse(p)
            check("clear old-format (%s): re-parses as none with empty cells" % label,
                  note.state == "none" and not (note.written or note.session or note.base), note.state)
        rc, o, e = run(p, ["clear"])
        check("clear after the overwrite is the already-empty case", rc == 0 and "이미 비어 있습니다" in o, repr(o + e))
        rc, o, e = run(os.path.join(d, "nope.md"), ["clear"])
        check("clear refuses absent and creates nothing", rc == 1 and not os.path.exists(os.path.join(d, "nope.md")), repr(o + e))
        check("clear absent: exact sentence", (o + e).splitlines() == ["HANDOFF.md가 없습니다 — 비울 수 없습니다. 아무것도 쓰지 않았습니다."], repr(o + e))
    # a verification failure restores the original
    with tempfile.TemporaryDirectory() as d:
        data = build("\r\n", written="2026-11-26", session="9f0b4edb", base=BASE)
        p = wr(d, data)
        module = load_module()
        module.cleared_ok = lambda old, after: False
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = module.main(["clear", "--file", p])
        check("clear: a failed verification restores the original", rc == 1 and rd(p) == data and "복구" in out.getvalue(), repr((rc, out.getvalue(), rd(p))))
        module = load_module()
        module.with_cleared = lambda note: b"changed"
        with contextlib.redirect_stdout(io.StringIO()):
            rc = module.main(["clear", "--file", p])
        check("clear: a result that fails the real verification is restored", rc == 1 and rd(p) == data, repr(rd(p)))
        module = load_module()
        note = module.parse(p)
        check("clear: the real verification refuses a changed header region",
              not module.cleared_ok(note, b"x" + blank("\r\n")) and module.cleared_ok(note, blank("\r\n")))


def t_blank_form():
    module = load_module()
    check("BLANK_FORM is built from the labels and the none sentence",
          getattr(module, "BLANK_FORM", None) == "# 세션 인수인계\n\n" + "\n".join(module.LABELS) + "\n\n" + module.NONE_SENTENCE + "\n", repr(getattr(module, "BLANK_FORM", None)))
    root = os.path.dirname(os.path.dirname(SCRIPT))
    with open(os.path.join(root, "HANDOFF.md"), "rb") as f:
        shipped = f.read().replace(b"\r\n", b"\n")
    check("the harness HANDOFF.md equals the blank form built in code", shipped == getattr(module, "BLANK_FORM", "").encode("utf-8"), repr(shipped))
    # a failed verification on an old-format file restores the original
    with tempfile.TemporaryDirectory() as d:
        data = "# 점검표\r\n\r\n- 하나\r\n".encode("utf-8")
        p = wr(d, data)
        original = module.replace_file
        module.replace_file = lambda path, old, new, accepted: original(path, old, new, lambda check_bytes: False)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = module.main(["clear", "--file", p])
        check("clear old-format: a failed verification restores the original", rc == 1 and rd(p) == data and "복구" in out.getvalue(), repr((rc, out.getvalue(), rd(p))))


def main():
    os.environ["GIT_CEILING_DIRECTORIES"] = tempfile.gettempdir()
    t_states()
    t_status_output()
    t_written()
    t_no_trailing_newline()
    t_mixed_eol()
    t_today()
    t_time()
    t_names()
    t_line_count()
    t_commits()
    t_clear()
    t_blank_form()
    print("%d passed, %d failed" % (sum(RESULTS), len(RESULTS) - sum(RESULTS)))
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
