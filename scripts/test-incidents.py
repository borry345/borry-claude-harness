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


# ---- resolve ----
BASE = ("# 사고 기록\n\n"
        "## #1 a (2026-01-01) — 해결됨 · 하네스\n- 사고: A\n- 원인: aa (확인됨 — x)\n- 해결: ff\n\n"
        "## #2 b (2026-01-02) — 미분석 · 프로젝트\n- 사고: B\n\n"
        "## #3 c (2026-01-03) — 미분석\n- 사고: C\n")


def conv(text, eol):
    return text.replace("\n", "\n" if eol == b"\n" else "\r\n").encode("utf-8")


def t_resolve_basic():
    for eol, label in ((b"\n", "lf"), (b"\r\n", "crlf")):
        with tempfile.TemporaryDirectory() as d:
            wr(d, conv(BASE, eol))
            rc, o, _ = run(d, ["resolve", "2", "--cause", "원인 가", "--confirmed", "재현함", "--fix", "훅 추가"])
            exp = conv(BASE.replace(
                "## #2 b (2026-01-02) — 미분석 · 프로젝트\n- 사고: B\n",
                "## #2 b (2026-01-02) — 해결됨 · 프로젝트\n- 사고: B\n- 원인: 원인 가 (확인됨 — 재현함)\n- 해결: 훅 추가\n"), eol)
            check("resolve basic " + label, rc == 0 and rd(d) == exp, repr(rd(d)))
            check("resolve msg " + label, "#2 갱신" in o and "해결됨" in o, o)
            rc, o, _ = run(d, ["open"])
            check("open after resolve " + label, "#2 b" not in o and "#3 c" in o, o)


def t_resolve_variants():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(BASE))
        rc, _, _ = run(d, ["resolve", "3", "--cause", "짐작", "--guess", "--fix", "임시"])
        data = rd(d).decode("utf-8")
        check("guess", rc == 0 and "— 추정\n- 사고: C\n- 원인: 짐작 (추정)\n- 해결: 임시\n" in data, data)
        rc, o, _ = run(d, ["open"])
        check("guess open", "#3 c" in o and "- 원인: 짐작 (추정)" in o, o)
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(BASE))
        rc, _, _ = run(d, ["resolve", "3", "--cause", "c", "--confirmed", "로그"])
        data = rd(d).decode("utf-8")
        check("no fix", rc == 0 and "— 미해결\n- 사고: C\n- 원인: c (확인됨 — 로그)\n" in data
              and "- 해결:" not in data.split("## #3")[1], data)
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(BASE))
        rc, _, _ = run(d, ["resolve", "3", "--cause", "c", "--confirmed", "로그", "--fix", "f", "--status", "해결 안 함"])
        check("status override", rc == 0 and "— 해결 안 함\n" in rd(d).decode("utf-8").split("## #3")[1])
    for extra, label in ((["--status", "끝남", "--guess"], "bad status"),
                         (["--status", "해결됨", "--confirmed", "x"], "solved w/o fix"),
                         ([], "no confirm flag"),
                         (["--guess", "--confirmed", "x"], "both"),
                         (["--confirmed", " "], "empty how")):
        with tempfile.TemporaryDirectory() as d:
            wr(d, inp(BASE))
            rc, o, _ = run(d, ["resolve", "3", "--cause", "c"] + extra)
            check("reject " + label, rc == 1 and rd(d) == inp(BASE) and o.strip() != "", o)
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(BASE))
        rc, o, _ = run(d, ["resolve", "3", "--confirmed", "x"])
        check("reject no cause", rc == 1 and rd(d) == inp(BASE), o)


def t_resolve_overwrite():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(BASE))
        rc, o, _ = run(d, ["resolve", "1", "--cause", "새", "--confirmed", "x", "--fix", "새 해결"])
        check("overwrite refused", rc == 1 and rd(d) == inp(BASE) and "--overwrite" in o, o)
        rc, o, _ = run(d, ["resolve", "1", "--cause", "새", "--confirmed", "x", "--fix", "새 해결", "--overwrite"])
        exp = BASE.replace("- 원인: aa (확인됨 — x)\n- 해결: ff\n", "- 원인: 새 (확인됨 — x)\n- 해결: 새 해결\n")
        check("overwrite allowed", rc == 0 and rd(d) == inp(exp), rd(d).decode("utf-8"))
    with tempfile.TemporaryDirectory() as d:  # empty existing lines are filled in place
        wr(d, inp("## #1 a (2026-01-01) — 미분석\n- 사고: A\n- 원인:\n- 해결:\n"))
        rc, _, _ = run(d, ["resolve", "1", "--cause", "c", "--confirmed", "x", "--fix", "f"])
        check("empty lines filled in place", rc == 0 and rd(d) == inp(
            "## #1 a (2026-01-01) — 해결됨\n- 사고: A\n- 원인: c (확인됨 — x)\n- 해결: f\n"), rd(d).decode("utf-8"))


def t_resolve_errors():
    cases = {
        "unknown number": BASE,
        "malformed header": "## #1 a (2026-01-01)\n- 사고: A\n",
        "header bad status": "## #1 a (2026-01-01) — 끝남\n- 사고: A\n",
        "duplicate number": BASE + "\n## #3 again (2026-01-04) — 미분석\n- 사고: D\n",
    }
    for label, txt in cases.items():
        with tempfile.TemporaryDirectory() as d:
            wr(d, inp(txt))
            num = "9" if label == "unknown number" else ("3" if label == "duplicate number" else "1")
            rc, o, _ = run(d, ["resolve", num, "--cause", "c", "--guess"])
            check("error " + label, rc == 1 and rd(d) == inp(txt) and o.strip() != "", o)
    with tempfile.TemporaryDirectory() as d:
        rc, o, _ = run(d, ["resolve", "1", "--cause", "c", "--guess"])
        check("error nofile", rc == 1 and not os.path.exists(os.path.join(d, "INCIDENTS.md")), o)


def t_resolve_positions():
    for eol in (b"\n", b"\r\n"):
        for final_nl in (True, False):
            with tempfile.TemporaryDirectory() as d:
                txt = conv(BASE, eol)
                if not final_nl:
                    txt = txt[:-len(eol)]
                wr(d, txt)
                rc, _, _ = run(d, ["resolve", "3", "--cause", "c", "--confirmed", "x", "--fix", "f"])
                head = txt[:txt.index(inp("## #3"))]
                exp = head + conv("## #3 c (2026-01-03) — 해결됨\n- 사고: C\n- 원인: c (확인됨 — x)\n- 해결: f", eol)
                exp += eol if final_nl else b""
                check("last entry %r nl=%s" % (eol, final_nl), rc == 0 and rd(d) == exp, repr(rd(d)[-120:]))


def t_resolve_extras():
    with tempfile.TemporaryDirectory() as d:
        txt = ("## #1 a (2026-01-01) — 미분석\n- 사고: A\n- 근거: 로그 12행\n- 메모: 보류\n\n"
               "## #2 b (2026-01-01) — 미분석\n- 사고: B\n")
        wr(d, inp(txt))
        rc, _, _ = run(d, ["resolve", "1", "--cause", "c", "--confirmed", "x", "--fix", "f"])
        exp = ("## #1 a (2026-01-01) — 해결됨\n- 사고: A\n- 원인: c (확인됨 — x)\n- 해결: f\n"
               "- 근거: 로그 12행\n- 메모: 보류\n\n## #2 b (2026-01-01) — 미분석\n- 사고: B\n")
        check("extra bullets kept", rc == 0 and rd(d) == inp(exp), rd(d).decode("utf-8"))


def t_resolve_flatten_and_input():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(BASE))
        args = ["resolve", "3", "--cause", "-", "--confirmed", "탭\t과\n줄", "--fix", "@fix.txt"]
        rc, _, _ = run(d, args, inp("첫째\n\t둘째  \r\n셋째\n"))
        check("file missing", rc == 1 and rd(d) == inp(BASE))
        with open(os.path.join(d, "fix.txt"), "wb") as f:
            f.write("﻿파일의\n해결\t내용\n".encode("utf-8"))
        rc, _, _ = run(d, args, inp("첫째\n\t둘째  \r\n셋째\n"))
        data = rd(d).decode("utf-8")
        check("flatten", rc == 0 and "- 원인: 첫째 둘째 셋째 (확인됨 — 탭 과 줄)\n- 해결: 파일의 해결 내용\n" in data
              and "\t" not in data, data)
        rc, o, _ = run(d, ["resolve", "3", "--cause", "-", "--fix", "-", "--guess", "--overwrite"], inp("x"))
        check("stdin twice", rc == 1, o)


def t_resolve_dry():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(BASE))
        rc, o, _ = run(d, ["resolve", "2", "--cause", "c", "--guess", "--dry-run"])
        check("dry run", rc == 0 and rd(d) == inp(BASE) and "- 원인: c (추정)" in o and "— 추정 · 프로젝트" in o, o)
        rc, o, _ = run(d, ["resolve", "1", "--cause", "c", "--guess", "--dry-run"])
        check("dry run refuses overwrite", rc == 1 and rd(d) == inp(BASE), o)


def t_resolve_after_add():
    with tempfile.TemporaryDirectory() as d:
        txt = ("# 사고 기록\n\n## #1 x (2026-11-19) — 해결됨 · 하네스\n- 사고: s\n- 원인: c (확인됨 — 원문)\n- 해결: f\n\n"
               "## #2 y (2026-11-20) — 해결됨 · 하네스\n- 사고: s2\n- 원인: #1과 같음\n- 해결: f2\n")
        wr(d, inp(txt))
        run(d, ["add", "--title", "셋째", "--incident", "가짜 사고", "--date", "2026-11-25"])
        rc, _, _ = run(d, ["resolve", "3", "--cause", "원인", "--confirmed", "실측", "--fix", "조치"])
        data = rd(d)
        check("after add", rc == 0 and data == inp(txt) + inp(
            "\n## #3 셋째 (2026-11-25) — 해결됨\n- 사고: 가짜 사고\n- 원인: 원인 (확인됨 — 실측)\n- 해결: 조치\n"), repr(data))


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
    t_resolve_basic()
    t_resolve_variants()
    t_resolve_overwrite()
    t_resolve_errors()
    t_resolve_positions()
    t_resolve_extras()
    t_resolve_flatten_and_input()
    t_resolve_dry()
    t_resolve_after_add()
    passed = sum(RESULTS)
    failed = len(RESULTS) - passed
    print("%d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
