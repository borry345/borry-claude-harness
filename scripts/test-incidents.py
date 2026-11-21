#!/usr/bin/env python3
"""Tests for incidents.py. Run: python scripts/test-incidents.py"""
import os
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "incidents.py")
RESULTS = []


def run(cwd, args, stdin=b""):
    p = subprocess.run([sys.executable, SCRIPT] + args, cwd=cwd, input=stdin,
                       capture_output=True)
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")


def rd(d, name="INCIDENTS.md"):
    with open(os.path.join(d, name), "rb") as f:
        return f.read()


def wr(d, data, name="INCIDENTS.md"):
    with open(os.path.join(d, name), "wb") as f:
        f.write(data)


def check(name, cond, detail=""):
    RESULTS.append(bool(cond))
    if not cond:
        print("FAIL: %s %s" % (name, detail))


def inp(s):
    return s.encode("utf-8")


def t_new_file(eol_bytes, label):
    with tempfile.TemporaryDirectory() as d:
        wr(d, b"# x" + eol_bytes, "CLAUDE.md")
        rc, o, _ = run(d, ["add", "--date", "2026-11-07"], inp("제목\n사고 내용\n"))
        exp = inp("# 사고 기록") + eol_bytes * 2 + inp(
            "## #1 제목 (2026-11-07) — 미분석") + eol_bytes + inp("- 사고: 사고 내용") + eol_bytes
        check("new " + label, rc == 0 and rd(d) == exp, repr(rd(d)))
        check("new msg " + label, o.strip() == "#1 추가 — INCIDENTS.md", o)


def t_numbering():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp("# h\n\n## #5 a (2026-01-01) — 해결됨\n- 사고: x\n\n## #12 b (2026-01-02) — 미분석\n\n## #3 c (2026-01-03) — 해결됨\n"))
        rc, o, _ = run(d, ["add", "--date", "2026-02-02"], inp("t\ni"))
        check("numbering", rc == 0 and o.startswith("#13 "), o)
        check("single blank sep", b"\n\n## #13 t" in rd(d) and b"\n\n\n" not in rd(d))


def t_legacy():
    with tempfile.TemporaryDirectory() as d:
        legacy = inp("# 일지\r\n\r\n- 2026-01-01 옛 형식 ## #7 아님\r\n- 끝\r\n")
        wr(d, legacy)
        rc, o, _ = run(d, ["add", "--date", "2026-02-02"], inp("t\ni"))
        data = rd(d)
        check("legacy", rc == 0 and data.startswith(legacy) and o.startswith("#1 "), o)


def t_eol_keep():
    for eol, label in ((b"\r\n", "crlf"), (b"\n", "lf")):
        with tempfile.TemporaryDirectory() as d:
            wr(d, b"# t" + eol + eol + b"## #1 a (2026-01-01) \xe2\x80\x94 \xed\x95\xb4\xea\xb2\xb0\xeb\x90\xa8" + eol)
            rc, _, _ = run(d, ["add"], inp("t\ni"))
            data = rd(d)
            ok = rc == 0 and b"\r\r" not in data
            if eol == b"\r\n":
                ok = ok and data.count(b"\n") == data.count(b"\r\n")
            else:
                ok = ok and b"\r" not in data
            check("keep " + label, ok, repr(data))


def t_no_trailing_newline():
    for eol, label in ((b"\r\n", "crlf"), (b"\n", "lf")):
        with tempfile.TemporaryDirectory() as d:
            wr(d, b"# t" + eol + eol + b"text")
            rc, _, _ = run(d, ["add"], inp("t\ni"))
            data = rd(d)
            check("no-nl " + label, rc == 0 and data.startswith(b"# t" + eol + eol + b"text" + eol + eol + b"## #1 ")
                  and data.endswith(eol) and not data.endswith(eol * 2), repr(data))


def t_special():
    with tempfile.TemporaryDirectory() as d:
        title = "`cmd` \"q\" 'a' $HOME 한글"
        inc = "$(rm) `x` \"y\" 'z' \\n 가나다"
        rc, _, _ = run(d, ["add", "--date", "2026-01-01"], inp(title + "\n" + inc + "\n"))
        data = rd(d)
        check("special", rc == 0 and inp("## #1 " + title + " (2026-01-01) — 미분석") in data
              and inp("- 사고: " + inc) in data)


def t_multiline():
    with tempfile.TemporaryDirectory() as d:
        rc, _, _ = run(d, ["add"], inp("\n\n제목\r\n첫째\n\n  둘째  \n셋째\n"))
        data = rd(d)
        check("multiline", rc == 0 and inp("- 사고: 첫째 둘째 셋째") in data and inp("제목 (") in data, repr(data))


def t_missing():
    for stdin, label in ((b"", "empty"), (inp("제목만\n"), "title-only"), (inp("\n\n"), "blank")):
        with tempfile.TemporaryDirectory() as d:
            orig = b"# keep\n"
            wr(d, orig)
            rc, o, _ = run(d, ["add"], stdin)
            check("missing " + label, rc == 1 and rd(d) == orig and o.strip() != "", o)
    with tempfile.TemporaryDirectory() as d:
        rc, _, _ = run(d, ["add", "--title", "only"])
        check("missing nofile", rc == 1 and not os.path.exists(os.path.join(d, "INCIDENTS.md")))


def t_options():
    with tempfile.TemporaryDirectory() as d:
        wr(d, b"# x\n", "CLAUDE.md")
        rc, _, _ = run(d, ["add", "--title", "제목", "--incident", "내용", "--date", "2026-03-03"])
        check("options", rc == 0 and rd(d).endswith(inp("## #1 제목 (2026-03-03) — 미분석\n- 사고: 내용\n")), repr(rd(d)))


def t_open():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp("# legacy\n## 옛 제목\n- x\n\n"
                  "## #1 a (2026-01-01) — 미분석\n- 사고: A\n\n"
                  "## #2 b (2026-01-01) — 해결됨 · 하네스\n- 사고: B\n- 원인: bb\n\n"
                  "## #3 c (2026-01-01) — 추정\n- 사고: C\n- 원인: cc\n\n"
                  "## #4 d (2026-01-01) — 해결 안 함\n- 사고: D\n\n"
                  "## #5 e (2026-01-01) — 미해결\n- 사고: E\n"))
        rc, o, _ = run(d, ["open"])
        check("open", rc == 0 and "#1 a" in o and "#3 c" in o and "#5 e" in o and "- 원인: cc" in o
              and "#2 b" not in o and "#4 d" not in o and "bb" not in o and "legacy" not in o, o)
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp("## #1 a (2026-01-01) — 해결됨\n- 사고: A\n"))
        rc, o, _ = run(d, ["open"])
        check("open none", rc == 0 and o.strip() == "열린 사고 없음", o)
        os.remove(os.path.join(d, "INCIDENTS.md"))
        rc, o, _ = run(d, ["open"])
        check("open nofile", rc == 0 and o.strip() == "열린 사고 없음", o)


def t_file_opt():
    with tempfile.TemporaryDirectory() as d:
        sub = os.path.join(d, "sub")
        os.mkdir(sub)
        rc, o, _ = run(d, ["--file", os.path.join("sub", "LOG.md"), "add", "--title", "t", "--incident", "i"])
        check("file opt", rc == 0 and os.path.isfile(os.path.join(sub, "LOG.md"))
              and not os.path.exists(os.path.join(d, "INCIDENTS.md")) and "LOG.md" in o, o)
        rc, o, _ = run(d, ["--file", os.path.join("sub", "LOG.md"), "open"])
        check("file opt open", "#1 t" in o, o)


def main():
    t_new_file(b"\r\n", "crlf")
    t_new_file(b"\n", "lf")
    t_numbering()
    t_legacy()
    t_eol_keep()
    t_no_trailing_newline()
    t_special()
    t_multiline()
    t_missing()
    t_options()
    t_open()
    t_file_opt()
    passed = sum(RESULTS)
    failed = len(RESULTS) - passed
    print("%d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
