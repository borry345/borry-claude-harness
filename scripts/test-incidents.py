#!/usr/bin/env python3
"""Tests for incidents.py (queue format). Run: python scripts/test-incidents.py

All tests use temp folders; the repository's own INCIDENTS.md is only ever read (copied), never written.
Dates are always injected with --date, so nothing depends on today's date.
"""
import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "incidents.py")
REPO_FILE = os.path.join(os.path.dirname(HERE), "INCIDENTS.md")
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


def conv(text, eol):
    return text.replace("\n", "\n" if eol == b"\n" else "\r\n").encode("utf-8")


EOLS = ((b"\n", "lf"), (b"\r\n", "crlf"))

# new-format file: queue of three entries, next number 5
NEW = ("# 사고 대기열\n\n다음 번호: 5\n\n"
       "## #2 a (2026-01-01) — 1회\n- 사고: A\n\n"
       "## #3 b (2026-01-02) — 1회\n- 사고: B\n\n"
       "## #4 c (2026-01-03) — 2회\n- 사고: C\n- 다시 (2026-01-04): C2\n")

# old-format file, same shape as the repository's INCIDENTS.md at the time of the change
OLD = ("# 사고 기록\n\n"
       "## #1 doc-gate가 좁은 터미널에서 수정 제안을 버림 (2026-11-19) — 해결됨 · 하네스\n"
       "- 사고: 테스트 18건 통과 상태에서 \"화면이 없어 적용 안 함\"으로 답함\n"
       "- 원인: PM의 지시서가 두 실패를 묶었다 (확인됨 — 지시서와 보고 원문)\n"
       "- 해결: 질문 창을 먼저 띄운다 (커밋 a71792b)\n\n"
       "## #2 줄바꿈 훅이 CRLF 파일을 LF로 바꿀 뻔함 (2026-11-20) — 해결됨 · 하네스\n"
       "- 사고: PM 지시서가 originalFile 줄바꿈을 잘못 적음\n"
       "- 원인: #1과 같음\n"
       "- 해결: 실행 직전에 줄바꿈을 기록해 둔다 (커밋 2f16cb9)\n")


# ---- add ----

def t_new_file():
    for eol, label in EOLS:
        with tempfile.TemporaryDirectory() as d:
            wr(d, b"# x" + eol, "CLAUDE.md")
            rc, o, _ = run(d, ["add", "--date", "2026-11-07"], inp("제목\n사고 내용\n"))
            exp = conv("# 사고 대기열\n\n다음 번호: 2\n\n## #1 제목 (2026-11-07) — 1회\n- 사고: 사고 내용\n", eol)
            check("new " + label, rc == 0 and rd(d) == exp, repr(rd(d)))
            check("new msg " + label, o.strip() == "#1 추가 — INCIDENTS.md (1회)", o)


def t_add_to_new_format():
    for eol, label in EOLS:
        with tempfile.TemporaryDirectory() as d:
            wr(d, conv(NEW, eol))
            rc, o, _ = run(d, ["add", "--title", "d", "--incident", "D", "--date", "2026-02-02"])
            exp = conv(NEW.replace("다음 번호: 5", "다음 번호: 6") + "\n## #5 d (2026-02-02) — 1회\n- 사고: D\n", eol)
            check("add new-format " + label, rc == 0 and rd(d) == exp and o.startswith("#5 "), repr(rd(d)))


def t_numbering():
    with tempfile.TemporaryDirectory() as d:  # header max (12) beats a stale top line (5)
        wr(d, inp("# 사고 대기열\n\n다음 번호: 5\n\n## #5 a (2026-01-01) — 1회\n- 사고: x\n\n"
                  "## #12 b (2026-01-02) — 1회\n- 사고: y\n\n## #3 c (2026-01-03) — 1회\n- 사고: z\n"))
        rc, o, _ = run(d, ["add", "--date", "2026-02-02"], inp("t\ni"))
        check("numbering max header", rc == 0 and o.startswith("#13 "), o)
        data = rd(d)
        check("numbering top updated", b"\n\n\xeb\x8b\xa4\xec\x9d\x8c" not in data[:3] and inp("다음 번호: 14\n") in data
              and inp("다음 번호: 5") not in data, repr(data))
        check("single blank sep", b"\n\n## #13 t" in data and b"\n\n\n" not in data)
    with tempfile.TemporaryDirectory() as d:  # top line (9) beats the headers (max 3)
        wr(d, inp("# 사고 대기열\n\n다음 번호: 9\n\n## #3 c (2026-01-03) — 1회\n- 사고: z\n"))
        rc, o, _ = run(d, ["add", "--date", "2026-02-02"], inp("t\ni"))
        check("numbering top wins", rc == 0 and o.startswith("#9 ") and inp("다음 번호: 10\n") in rd(d), o)


def t_add_old_format():
    for eol, label in EOLS:
        for final_nl in (True, False):
            with tempfile.TemporaryDirectory() as d:
                old = conv(OLD, eol)
                if not final_nl:
                    old = old[:-len(eol)]
                wr(d, old)
                rc, o, _ = run(d, ["add", "--title", "새", "--incident", "내용", "--date", "2026-11-27"])
                title_end = old.index(eol) + len(eol)
                ins = eol + inp("다음 번호: 4") + eol
                body = old[title_end:]
                pad = (b"" if final_nl else eol) + eol
                exp = inp("# 사고 대기열") + old[old.index(eol):title_end] + ins + body + pad + conv("## #3 새 (2026-11-27) — 1회\n- 사고: 내용\n", eol)
                check("add old-format %s nl=%s" % (label, final_nl), rc == 0 and rd(d) == exp and o.startswith("#3 "),
                      repr(rd(d)))
                # bytes outside the one inserted line and the appended entry are untouched
                data = rd(d)
                check("old-format bytes kept %s nl=%s" % (label, final_nl),
                      data.startswith(inp("# 사고 대기열") + eol) and (old[title_end:] in data), "")


def t_eol_keep():
    for eol, label in EOLS:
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
    for eol, label in EOLS:
        with tempfile.TemporaryDirectory() as d:
            wr(d, b"# t" + eol + eol + b"text")
            rc, _, _ = run(d, ["add"], inp("t\ni"))
            data = rd(d)
            check("no-nl " + label, rc == 0 and data.startswith(b"# t" + eol + eol + inp("다음 번호: 2") + eol)
                  and b"text" + eol + eol + b"## #1 " in data and data.endswith(eol) and not data.endswith(eol * 2),
                  repr(data))


def t_special():
    with tempfile.TemporaryDirectory() as d:
        title = "`cmd` \"q\" 'a' $HOME 한글"
        inc = "$(rm) `x` \"y\" 'z' \\n 가나다"
        rc, _, _ = run(d, ["add", "--date", "2026-01-01"], inp(title + "\n" + inc + "\n"))
        data = rd(d)
        check("special", rc == 0 and inp("## #1 " + title + " (2026-01-01) — 1회") in data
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
            check("missing " + label, rc == 1 and rd(d) == orig and "제목과 사고 내용이 모두 필요합니다." in o, o)
    with tempfile.TemporaryDirectory() as d:
        rc, _, _ = run(d, ["add", "--title", "only"])
        check("missing nofile", rc == 1 and not os.path.exists(os.path.join(d, "INCIDENTS.md")))


def t_dup_title():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(NEW))
        rc, o, _ = run(d, ["add", "--title", "  b ", "--incident", "again", "--date", "2026-02-02"])
        check("dup title", rc == 1 and rd(d) == inp(NEW) and "같은 제목의 항목 #3이 있습니다" in o
              and "again 3" in o and o.strip().endswith("아무것도 쓰지 않았습니다."), o)
        rc, o, _ = run(d, ["add", "--title", "b2", "--incident", "x", "--date", "2026-02-02"])
        check("similar title ok", rc == 0 and o.startswith("#5 "), o)


def t_options():
    with tempfile.TemporaryDirectory() as d:
        wr(d, b"# x\n", "CLAUDE.md")
        rc, _, _ = run(d, ["add", "--title", "제목", "--incident", "내용", "--date", "2026-03-03"])
        check("options", rc == 0 and rd(d).endswith(inp("## #1 제목 (2026-03-03) — 1회\n- 사고: 내용\n")), repr(rd(d)))


def t_file_opt():
    with tempfile.TemporaryDirectory() as d:
        sub = os.path.join(d, "sub")
        os.mkdir(sub)
        rc, o, _ = run(d, ["--file", os.path.join("sub", "LOG.md"), "add", "--title", "t", "--incident", "i"])
        check("file opt", rc == 0 and os.path.isfile(os.path.join(sub, "LOG.md"))
              and not os.path.exists(os.path.join(d, "INCIDENTS.md")) and "LOG.md" in o, o)
        rc, o, _ = run(d, ["--file", os.path.join("sub", "LOG.md"), "list"])
        check("file opt list", "#1 t — 1회" in o, o)


# ---- again ----

def t_again():
    for eol, label in EOLS:
        with tempfile.TemporaryDirectory() as d:
            wr(d, conv(NEW, eol))
            rc, o, _ = run(d, ["again", "2", "--note", "A 또", "--date", "2026-02-03"])
            exp = conv(NEW.replace("## #2 a (2026-01-01) — 1회\n- 사고: A\n",
                                   "## #2 a (2026-01-01) — 2회\n- 사고: A\n- 다시 (2026-02-03): A 또\n"), eol)
            check("again middle " + label, rc == 0 and rd(d) == exp, repr(rd(d)))
            lines = o.splitlines()
            check("again msg " + label, lines[0] == "#2 횟수 2회 — INCIDENTS.md" and len(lines) == 2
                  and "장치로 옮길 차례입니다" in lines[1] and "장치로 옮길 때" in lines[1], o)
            rc, o, _ = run(d, ["again", "4", "--note", "C 셋째", "--date", "2026-02-04"])
            exp2 = exp.replace(conv("- 다시 (2026-01-04): C2\n", eol),
                               conv("- 다시 (2026-01-04): C2\n- 다시 (2026-02-04): C 셋째\n", eol)).replace(
                conv("— 2회\n- 사고: C", eol), conv("— 3회\n- 사고: C", eol))
            check("again last " + label, rc == 0 and rd(d) == exp2 and o.startswith("#4 횟수 3회"), repr(rd(d)))


def t_again_no_final_nl():
    for eol, label in EOLS:
        with tempfile.TemporaryDirectory() as d:
            txt = conv(NEW, eol)[:-len(eol)]
            wr(d, txt)
            rc, o, _ = run(d, ["again", "4", "--note", "끝", "--date", "2026-02-04"])
            exp = conv(NEW.replace("— 2회", "— 3회"), eol)[:-len(eol)] + eol + conv("- 다시 (2026-02-04): 끝", eol)
            check("again no final nl " + label, rc == 0 and rd(d) == exp, repr(rd(d)[-80:]))


def t_again_input():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(NEW))
        rc, _, _ = run(d, ["again", "3", "--date", "2026-02-03"], inp("\n 첫째\n\n둘째  \r\n"))
        check("again stdin flatten", rc == 0 and inp("- 다시 (2026-02-03): 첫째 둘째\n") in rd(d), rd(d).decode("utf-8"))


def t_again_errors():
    cases = [
        ("unknown number", NEW, ["again", "9", "--note", "x"], "#9"),
        ("empty note", NEW, ["again", "2", "--note", "  "], ""),
        ("no note", NEW, ["again", "2"], ""),
        ("duplicate number", NEW + "\n## #3 dup (2026-01-04) — 1회\n- 사고: D\n", ["again", "3", "--note", "x"], "여러 번"),
        ("old format", OLD, ["again", "1", "--note", "x"], "옛 양식 항목입니다. close로 지우고 add로 다시 적으세요"),
        ("malformed header", "## #1 a (2026-01-01)\n- 사고: A\n", ["again", "1", "--note", "x"], "형식"),
    ]
    for label, txt, args, needle in cases:
        with tempfile.TemporaryDirectory() as d:
            wr(d, inp(txt))
            rc, o, _ = run(d, args)
            check("again error " + label, rc == 1 and rd(d) == inp(txt) and needle in o
                  and o.strip().endswith("아무것도 쓰지 않았습니다."), o)
    with tempfile.TemporaryDirectory() as d:
        rc, o, _ = run(d, ["again", "1", "--note", "x"])
        check("again nofile", rc == 1 and not os.path.exists(os.path.join(d, "INCIDENTS.md")), o)


# ---- close ----

def entry_text(num):
    return {2: "## #2 a (2026-01-01) — 1회\n- 사고: A\n",
            3: "## #3 b (2026-01-02) — 1회\n- 사고: B\n",
            4: "## #4 c (2026-01-03) — 2회\n- 사고: C\n- 다시 (2026-01-04): C2\n"}[num]


def t_close_positions():
    top = "# 사고 대기열\n\n다음 번호: 5\n\n"
    cases = {
        2: top + entry_text(3) + "\n" + entry_text(4),
        3: top + entry_text(2) + "\n" + entry_text(4),
        4: top + entry_text(2) + "\n" + entry_text(3),
    }
    for eol, label in EOLS:
        for num, exp_txt in cases.items():
            with tempfile.TemporaryDirectory() as d:
                wr(d, conv(NEW, eol))
                rc, o, _ = run(d, ["close", str(num)])
                check("close #%d %s" % (num, label), rc == 0 and rd(d) == conv(exp_txt, eol), repr(rd(d)))
                lines = o.split("\n")
                body = entry_text(num).rstrip("\n").split("\n")
                check("close msg #%d %s" % (num, label),
                      lines[0] == "#%d 삭제 — INCIDENTS.md" % num
                      and lines[1] == "아래 내용을 커밋 메시지의 \"왜\"에 옮기세요."
                      and lines[2:2 + len(body)] == body
                      and o.rstrip("\n").endswith("다음 번호: 5") and "\r" not in o, o)


def t_close_only_and_all():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp("# 사고 대기열\n\n다음 번호: 2\n\n## #1 a (2026-01-01) — 1회\n- 사고: A\n"))
        rc, o, _ = run(d, ["close", "1"])
        check("close only entry", rc == 0 and rd(d) == inp("# 사고 대기열\n\n다음 번호: 2\n"), repr(rd(d)))
        rc, o, _ = run(d, ["add", "--title", "다음", "--incident", "x", "--date", "2026-02-02"])
        check("add after emptied", rc == 0 and o.startswith("#2 ")
              and rd(d) == inp("# 사고 대기열\n\n다음 번호: 3\n\n## #2 다음 (2026-02-02) — 1회\n- 사고: x\n"), repr(rd(d)))


def t_close_no_final_nl():
    for eol, label in EOLS:
        with tempfile.TemporaryDirectory() as d:
            wr(d, conv(NEW, eol)[:-len(eol)])
            rc, _, _ = run(d, ["close", "4"])
            exp = conv("# 사고 대기열\n\n다음 번호: 5\n\n" + entry_text(2) + "\n" + entry_text(3), eol)
            check("close last no final nl " + label, rc == 0 and rd(d) == exp, repr(rd(d)))


def t_number_reuse():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(NEW))
        run(d, ["close", "4"])
        rc, o, _ = run(d, ["add", "--title", "새", "--incident", "x", "--date", "2026-02-02"])
        check("no reuse after close of last", rc == 0 and o.startswith("#5 "), o)
    with tempfile.TemporaryDirectory() as d:  # top line removed by hand: close creates it first
        txt = "# 사고 대기열\n\n## #1 a (2026-01-01) — 1회\n- 사고: A\n\n## #2 b (2026-01-02) — 1회\n- 사고: B\n\n## #3 c (2026-01-03) — 1회\n- 사고: C\n"
        wr(d, inp(txt))
        rc, o, _ = run(d, ["close", "3"])
        check("close creates top line", rc == 0 and inp("다음 번호: 4\n") in rd(d) and o.rstrip("\n").endswith("다음 번호: 4"), repr(rd(d)))
        rc, o, _ = run(d, ["add", "--title", "새", "--incident", "x", "--date", "2026-02-02"])
        check("add after close w/o top", rc == 0 and o.startswith("#4 "), o)
    with tempfile.TemporaryDirectory() as d:  # stale top line smaller than the max header
        wr(d, inp("# 사고 대기열\n\n다음 번호: 2\n\n## #7 a (2026-01-01) — 1회\n- 사고: A\n"))
        rc, o, _ = run(d, ["close", "7"])
        check("close fixes stale top", rc == 0 and inp("다음 번호: 8\n") in rd(d), repr(rd(d)))


def t_close_old_format():
    for eol, label in EOLS:
        with tempfile.TemporaryDirectory() as d:
            wr(d, conv(OLD, eol))
            rc, o, _ = run(d, ["close", "1"])
            first = OLD.split("\n\n## #2")[0].split("\n\n", 1)[1]
            check("close old #1 " + label, rc == 0 and rd(d) == conv(
                "# 사고 대기열\n\n다음 번호: 3\n\n## #2" + OLD.split("\n\n## #2", 1)[1], eol), repr(rd(d)))
            check("close old shows entry " + label, first.split("\n")[0] in o and "- 원인: PM의" in o
                  and o.rstrip("\n").endswith("다음 번호: 3"), o)
            rc, o, _ = run(d, ["close", "2"])
            check("close old #2 " + label, rc == 0 and rd(d) == conv("# 사고 대기열\n\n다음 번호: 3\n", eol), repr(rd(d)))
            rc, o, _ = run(d, ["add", "--title", "새", "--incident", "x", "--date", "2026-11-27"])
            check("add after closing old " + label, rc == 0 and o.startswith("#3 ")
                  and rd(d) == conv("# 사고 대기열\n\n다음 번호: 4\n\n## #3 새 (2026-11-27) — 1회\n- 사고: x\n", eol), repr(rd(d)))


def t_close_errors():
    cases = [("unknown number", NEW, "9", "#9"),
             ("duplicate number", NEW + "\n## #3 dup (2026-01-04) — 1회\n- 사고: D\n", "3", "여러 번")]
    for label, txt, num, needle in cases:
        with tempfile.TemporaryDirectory() as d:
            wr(d, inp(txt))
            rc, o, _ = run(d, ["close", num])
            check("close error " + label, rc == 1 and rd(d) == inp(txt) and needle in o
                  and o.strip().endswith("아무것도 쓰지 않았습니다."), o)
    with tempfile.TemporaryDirectory() as d:
        rc, o, _ = run(d, ["close", "1"])
        check("close nofile", rc == 1 and not os.path.exists(os.path.join(d, "INCIDENTS.md")), o)


# ---- list ----

def t_list():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(NEW))
        rc, o, _ = run(d, ["list"])
        check("list", rc == 0 and o == "#2 a — 1회\n#3 b — 1회\n#4 c — 2회\n", o)
        rc, o, _ = run(d, ["list", "--full"])
        exp = "\n".join(entry_text(n).rstrip("\n") + "\n" for n in (2, 3, 4))
        check("list --full", rc == 0 and o == exp, o)
    with tempfile.TemporaryDirectory() as d:
        wr(d, conv(NEW, b"\r\n"))
        rc, o, _ = run(d, ["list", "--full"])
        check("list crlf output has no CR", rc == 0 and "\r" not in o and "## #4 c" in o, repr(o))
    with tempfile.TemporaryDirectory() as d:
        rc, o, _ = run(d, ["list"])
        check("list nofile", rc == 0 and o.strip() == "열린 사고 없음", o)
        wr(d, inp("# 사고 대기열\n\n다음 번호: 3\n"))
        rc, o, _ = run(d, ["list"])
        check("list empty", rc == 0 and o.strip() == "열린 사고 없음", o)
        rc, o, _ = run(d, ["list", "--full"])
        check("list empty full", rc == 0 and o.strip() == "열린 사고 없음", o)
    with tempfile.TemporaryDirectory() as d:  # old-format entries mixed in
        mixed = OLD + "\n## #3 새 (2026-11-27) — 1회\n- 사고: x\n"
        wr(d, inp(mixed))
        rc, o, _ = run(d, ["list"])
        lines = o.rstrip("\n").split("\n")
        check("list mixed", rc == 0 and len(lines) == 4 and lines[0].startswith("#1 ") and lines[0].endswith(" — 옛 양식")
              and lines[1].startswith("#2 ") and lines[1].endswith(" — 옛 양식") and lines[2] == "#3 새 — 1회"
              and lines[3] == "옛 양식 항목 2건 — close로 지우세요", o)
        rc, o, _ = run(d, ["list", "--full"])
        check("list mixed full", rc == 0 and "- 해결: 질문 창을 먼저 띄운다" in o and "## #3 새 (2026-11-27) — 1회" in o
              and o.rstrip("\n").endswith("옛 양식 항목 2건 — close로 지우세요"), o)


def t_list_repo_copy():
    """Copy of the repository's real (old-format) INCIDENTS.md: list, close 1, close 2, then add is #3."""
    if not os.path.isfile(REPO_FILE):
        print("skip: repository INCIDENTS.md not found")
        return
    with open(REPO_FILE, "rb") as f:
        real = f.read()
    if not (real.startswith("# 사고 기록".encode("utf-8")) and b"## #2 " in real and "다음 번호".encode("utf-8") not in real):
        print("skip: repository INCIDENTS.md is no longer the old format")
        return
    with tempfile.TemporaryDirectory() as d:
        wr(d, real)
        rc, o, _ = run(d, ["list"])
        check("real copy list", rc == 0 and o.count(" — 옛 양식") == 2 and "옛 양식 항목 2건" in o, o)
        rc, o, _ = run(d, ["close", "1"])
        check("real copy close 1", rc == 0 and "다음 번호: 3" in o and b"## #1 " not in rd(d), o)
        rc, o, _ = run(d, ["close", "2"])
        check("real copy close 2", rc == 0 and b"## #" not in rd(d), o)
        eol = b"\r\n" if real.count(b"\r\n") * 2 > real.count(b"\n") else b"\n"
        rc, o, _ = run(d, ["add", "--title", "새", "--incident", "x", "--date", "2026-11-27"])
        data = rd(d)
        check("real copy add is #3", rc == 0 and o.startswith("#3 ") and data.startswith("# 사고 대기열".encode("utf-8") + eol)
              and (b"\r\n" not in data or data.count(b"\n") == data.count(b"\r\n")), repr(data))


def t_title_rename():
    base = "# 사고 기록\n\n다음 번호: 3\n\n## #2 a (2026-01-01) — 1회\n- 사고: A\n\n## #1 b (2026-01-02) — 1회\n- 사고: B\n"
    cmds = {"add": ["add", "--title", "z", "--incident", "z", "--date", "2026-02-02"],
            "again": ["again", "2", "--note", "n", "--date", "2026-02-02"],
            "close": ["close", "1"]}
    for eol, label in EOLS:
        for name, argv in cmds.items():
            with tempfile.TemporaryDirectory() as d:
                wr(d, conv(base, eol))
                rc, _, _ = run(d, argv)
                data = rd(d)
                check("title renamed %s %s" % (name, label),
                      rc == 0 and data.startswith(inp("# 사고 대기열") + eol + eol)
                      and inp("# 사고 기록") not in data and b"\r\r" not in data
                      and (eol != b"\r\n" or data.count(b"\n") == data.count(b"\r\n")), repr(data))
            for other in ("# 사고 기록 (옛)", "# 일지", "#  사고 기록", "# 사고 기록 "):
                with tempfile.TemporaryDirectory() as d:  # other titles and lookalikes stay
                    txt = other + "\n\n다음 번호: 3\n\n## #2 a (2026-01-01) — 1회\n- 사고: A\n"
                    wr(d, conv(txt, eol))
                    rc, _, _ = run(d, ["close", "2"] if name == "close" else argv)
                    check("other title kept %s %s %r" % (name, label, other),
                          rc == 0 and rd(d).startswith(conv(other + "\n", eol)), repr(rd(d)[:40]))
    with tempfile.TemporaryDirectory() as d:  # list never writes
        wr(d, inp(base))
        rc, _, _ = run(d, ["list"])
        check("list keeps old title", rc == 0 and rd(d) == inp(base))
    with tempfile.TemporaryDirectory() as d:  # a lone title line without newline
        wr(d, inp("# 사고 기록"))
        rc, _, _ = run(d, ["add", "--title", "z", "--incident", "z", "--date", "2026-02-02"])
        check("title only file", rc == 0 and rd(d).startswith(inp("# 사고 대기열")) and inp("사고 기록") not in rd(d) and b"## #1 z" in rd(d), repr(rd(d)))
    mod = load_module()  # the write verification must accept the renamed line
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(base))
        rc, o = call(mod, ["--file", os.path.join(d, "INCIDENTS.md"), "close", "1"])
        check("verify allows rename", rc == 0 and rd(d).startswith(inp("# 사고 대기열\n")), o)


# ---- removed commands ----

def t_removed_commands():
    with tempfile.TemporaryDirectory() as d:
        wr(d, inp(NEW))
        rc, o, _ = run(d, ["resolve", "2", "--cause", "c", "--guess"])
        check("resolve gone", rc == 1 and o.strip() == "resolve는 없어졌습니다. 원인과 해결은 커밋 메시지에 씁니다(incidents 스킬 \"장치로 옮길 때\").", o)
        rc, o, _ = run(d, ["open"])
        check("open gone", rc == 1 and o.strip() == "open은 list로 바뀌었습니다.", o)
        rc, o, _ = run(d, ["--file", "INCIDENTS.md", "resolve"])
        check("resolve gone with --file", rc == 1 and o.startswith("resolve는 없어졌습니다."), o)
        check("untouched", rd(d) == inp(NEW))


# ---- write verification (in-process, failures injected) ----

def load_module():
    spec = importlib.util.spec_from_file_location("incidents_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def call(mod, argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = mod.main(argv)
    return rc, buf.getvalue()


def t_write_verification():
    mod = load_module()
    cmds = [["add", "--title", "z", "--incident", "z", "--date", "2026-02-02"],
            ["again", "3", "--note", "n", "--date", "2026-02-02"],
            ["close", "3"]]
    for argv in cmds:
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "INCIDENTS.md")
            wr(d, inp(NEW))
            real_verify = mod.verify_edits
            mod.verify_edits = lambda *a, **k: False
            try:
                rc, o = call(mod, ["--file", path] + argv)
            finally:
                mod.verify_edits = real_verify
            check("verify fail %s" % argv[0], rc == 1 and rd(d) == inp(NEW) and "개행" in o
                  and o.strip().endswith("아무것도 쓰지 않았습니다."), o)
            # the read-back after writing is corrupted: the original must be restored
            real_read = mod.read_back
            mod.read_back = lambda p: b"garbage"
            try:
                rc, o = call(mod, ["--file", path] + argv)
            finally:
                mod.read_back = real_read
            check("readback fail restores %s" % argv[0], rc == 1 and rd(d) == inp(NEW) and "원본을 복구했습니다" in o, o)
    with tempfile.TemporaryDirectory() as d:  # a new file is removed again when the read-back fails
        path = os.path.join(d, "INCIDENTS.md")
        real_read = mod.read_back
        mod.read_back = lambda p: b"garbage"
        try:
            rc, o = call(mod, ["--file", path, "add", "--title", "z", "--incident", "z"])
        finally:
            mod.read_back = real_read
        check("readback fail removes new file", rc == 1 and not os.path.exists(path), o)


# ---- open_entries (contract used by scripts/harness_hook/modes.py) ----

def t_open_entries():
    mod = load_module()
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "INCIDENTS.md")
        wr(d, inp(NEW))
        check("open_entries new", mod.open_entries(p) == [(2, "a", 1), (3, "b", 1), (4, "c", 2)], mod.open_entries(p))
        wr(d, inp(OLD + "\n## #3 새 (2026-11-27) — 1회\n- 사고: x\n"))
        got = mod.open_entries(p)
        check("open_entries old", len(got) == 3 and got[0][0] == 1 and got[0][2] is None
              and got[0][1] == "doc-gate가 좁은 터미널에서 수정 제안을 버림 (2026-11-19) — 해결됨 · 하네스"
              and got[1][0] == 2 and got[1][2] is None and got[2] == (3, "새", 1), got)
        wr(d, conv(NEW, b"\r\n"))
        check("open_entries crlf", mod.open_entries(p) == [(2, "a", 1), (3, "b", 1), (4, "c", 2)])
        wr(d, b"\xff\xfe\x00 not utf8 \x80\n## #1 x (2026-01-01) \xe2\x80\x94 1\xed\x9a\x8c\n")
        check("open_entries bad bytes no raise", isinstance(mod.open_entries(p), list))
        wr(d, b"")
        check("open_entries empty", mod.open_entries(p) == [])
        check("open_entries missing", mod.open_entries(os.path.join(d, "none.md")) == [])
        check("open_entries directory", mod.open_entries(d) == [])
        check("open_entries bad arg", mod.open_entries(None) == [])


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    for fn in (t_new_file, t_add_to_new_format, t_numbering, t_add_old_format, t_eol_keep, t_no_trailing_newline, t_special, t_multiline, t_missing, t_dup_title, t_options, t_file_opt, t_again, t_again_no_final_nl, t_again_input, t_again_errors, t_close_positions, t_close_only_and_all, t_close_no_final_nl, t_number_reuse, t_close_old_format, t_close_errors, t_list, t_list_repo_copy, t_title_rename, t_removed_commands, t_write_verification, t_open_entries):
        try:
            fn()
        except Exception as e:  # a crashing test counts as one failure
            check(fn.__name__ + " crashed", False, repr(e))
    passed = sum(RESULTS)
    failed = len(RESULTS) - passed
    print("%d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
