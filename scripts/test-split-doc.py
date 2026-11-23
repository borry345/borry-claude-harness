#!/usr/bin/env python3
"""Tests for split-doc.py. Run: python scripts/test-split-doc.py"""
import json
import os
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "split-doc.py")
RESULTS = []


def run(cwd, args):
    p = subprocess.run([sys.executable, SCRIPT] + args, cwd=cwd, capture_output=True)
    # text-mode stdout on Windows writes CRLF; normalise for comparisons
    out = p.stdout.decode("utf-8").replace("\r\n", "\n")
    return p.returncode, out, p.stderr.decode("utf-8")


def rd(*parts):
    with open(os.path.join(*parts), "rb") as f:
        return f.read()


def wr(data, *parts):
    with open(os.path.join(*parts), "wb") as f:
        f.write(data)


def check(name, cond, detail=""):
    RESULTS.append(bool(cond))
    if not cond:
        print("FAIL: %s %s" % (name, detail))


def u(s):
    return s.encode("utf-8")


def reassemble(d, folder="out"):
    idx = json.loads(rd(d, folder, "_index.json").decode("utf-8"))
    return b"".join(rd(d, folder, p["file"]) for p in idx["parts"]), idx


DOC = ("# 제목\n\n머리말\n\n## 1. 개요\n본문1\n\n## 2. 기능\n\n### F1. 하나\nf1\n\n"
       "### F2. 둘\nf2\n\n## 3. 끝\n끝 본문\n")


def t_eols():
    for label, conv in (("lf", lambda s: u(s)),
                        ("crlf", lambda s: u(s).replace(b"\n", b"\r\n")),
                        ("mixed", None)):
        with tempfile.TemporaryDirectory() as d:
            if conv is None:
                lines = DOC.split("\n")
                data = b"".join(u(l) + (b"\r\n" if i % 2 else b"\n") for i, l in enumerate(lines[:-1]))
                data += b"tail-no-eol"
            else:
                data = conv(DOC)
            wr(data, d, "DOC.md")
            rc, o, _ = run(d, ["DOC.md", "--out", "out", "--write", "--remove-original"])
            joined, idx = reassemble(d)
            check("eol %s rc" % label, rc == 0, o)
            check("eol %s bytes" % label, joined == data)
            check("eol %s removed" % label, not os.path.exists(os.path.join(d, "DOC.md")))
            # preamble + ## 1, ## 2, ## 3 = 4 parts at level 2
            check("eol %s count" % label, len(idx["parts"]) == 4, str(len(idx["parts"])))
            rc, o, _ = run(d, ["--verify", "-", "out"])
            check("eol %s verify manifest" % label, rc == 0, o)


def t_deep():
    with tempfile.TemporaryDirectory() as d:
        wr(u(DOC), d, "DOC.md")
        rc, o, _ = run(d, ["DOC.md", "--out", "out", "--deep", "## 2."])
        check("deep dry rc", rc == 0 and "6개 파트" in o and "### F1. 하나" in o, o)
        rc, o, _ = run(d, ["DOC.md", "--out", "out", "--level", "3"])
        check("level3 dry", rc == 0 and "3개 파트" in o, o)


def t_fence():
    doc = "# t\n\n## A\n```\n## not heading\n```\n~~~~\n## nor this\n~~~\n## still fence\n~~~~\n## B\nx\n"
    with tempfile.TemporaryDirectory() as d:
        wr(u(doc), d, "F.md")
        rc, o, _ = run(d, ["F.md", "--out", "out", "--write"])
        joined, idx = reassemble(d)
        heads = [p["heading"] for p in idx["parts"]]
        check("fence", rc == 0 and heads == ["(preamble)", "## A", "## B"] and joined == u(doc), str(heads))


def t_preamble():
    with tempfile.TemporaryDirectory() as d:
        wr(u("앞\n## A\n"), d, "P.md")
        rc, o, _ = run(d, ["P.md", "--out", "out", "--write"])
        joined, idx = reassemble(d)
        check("preamble", idx["parts"][0]["file"] == "00-preamble.md" and rd(d, "out", "00-preamble.md") == u("앞\n"), o)
        wr(u("## A\nx\n"), d, "N.md")
        rc, o, _ = run(d, ["N.md", "--out", "out2", "--write"])
        check("no preamble part", rc == 0 and not os.path.exists(os.path.join(d, "out2", "00-preamble.md"))
              and os.path.exists(os.path.join(d, "out2", "01-a.md")), o)


def t_dups():
    doc = "## 같은\na\n## 같은\nb\n## 같은\nc\n"
    with tempfile.TemporaryDirectory() as d:
        wr(u(doc), d, "D.md")
        rc, o, _ = run(d, ["D.md", "--out", "out", "--write"])
        joined, idx = reassemble(d)
        names = [p["file"] for p in idx["parts"]]
        check("dups", rc == 0 and len(set(names)) == 3 and joined == u(doc), str(names))
        # plan with duplicate headings: next occurrence wins, in order
        wr(u("## 같은\tfirst.md\n## 같은\tsecond.md\n"), d, "plan.txt")
        rc, o, _ = run(d, ["D.md", "--out", "out2", "--plan", "plan.txt", "--write"])
        check("dups plan", rc == 0 and rd(d, "out2", "first.md") == u("## 같은\na\n")
              and rd(d, "out2", "second.md") == u("## 같은\nb\n## 같은\nc\n"), o)
        # plan names colliding case-insensitively
        wr(u("## 같은\tA.md\n## 같은\ta.md\n"), d, "plan2.txt")
        rc, o, _ = run(d, ["D.md", "--out", "out3", "--plan", "plan2.txt", "--write"])
        check("plan name collision", rc == 1 and not os.path.exists(os.path.join(d, "out3")), o)


def t_exact():
    doc = "## 5. 신규\n### 5.0 소개\na\n### 5.1 훅\nb\n### 5.10 열\nc\n"
    with tempfile.TemporaryDirectory() as d:
        wr(u(doc), d, "E.md")
        wr(u("### 5.1 훅\tone.md\n"), d, "plan.txt")
        rc, o, _ = run(d, ["E.md", "--out", "out", "--plan", "plan.txt", "--write"])
        joined, idx = reassemble(d)
        # "5.1 훅" must not match "5.10 열" or "5.0 소개"; the rest is preamble
        check("exact plan", rc == 0 and rd(d, "out", "one.md") == u("### 5.1 훅\nb\n### 5.10 열\nc\n")
              and joined == u(doc), o)
        wr(u("### 5.1\tone.md\n"), d, "bad.txt")
        rc, o, _ = run(d, ["E.md", "--out", "out9", "--plan", "bad.txt", "--write"])
        check("prefix does not match", rc == 1 and not os.path.exists(os.path.join(d, "out9")), o)
        wr(u("### 5.1 훅\n### 5.0 소개\n"), d, "order.txt")
        rc, o, _ = run(d, ["E.md", "--out", "out8", "--plan", "order.txt", "--write"])
        check("plan order enforced", rc == 1 and "어긋" in o, o)
        # deep prefix is a prefix of the section heading line, not a regex
        rc, o, _ = run(d, ["E.md", "--out", "o", "--level", "2", "--deep", "## 5."])
        check("deep 5.x", "4개 파트" in o, o)
        rc, o, _ = run(d, ["E.md", "--out", "o", "--level", "2", "--deep", "## 5.0"])
        check("deep exact prefix", "1개 파트" in o, o)


def t_nonempty():
    with tempfile.TemporaryDirectory() as d:
        wr(u(DOC), d, "DOC.md")
        os.mkdir(os.path.join(d, "out"))
        wr(b"keep", d, "out", "x.txt")
        rc, o, _ = run(d, ["DOC.md", "--out", "out", "--write", "--remove-original"])
        check("nonempty refuse", rc == 1 and os.listdir(os.path.join(d, "out")) == ["x.txt"]
              and os.path.exists(os.path.join(d, "DOC.md")), o)
        rc, o, _ = run(d, ["DOC.md", "--out", "out", "--write", "--force-nonempty"])
        check("force-nonempty", rc == 0 and os.path.exists(os.path.join(d, "out", "x.txt"))
              and os.path.exists(os.path.join(d, "DOC.md")), o)
        # empty existing folder is fine
        os.mkdir(os.path.join(d, "empty"))
        rc, o, _ = run(d, ["DOC.md", "--out", "empty", "--write"])
        check("empty folder ok", rc == 0, o)


def t_tamper():
    with tempfile.TemporaryDirectory() as d:
        wr(u(DOC), d, "DOC.md")
        rc, o, _ = run(d, ["DOC.md", "--out", "out", "--write"])
        check("tamper setup", rc == 0 and os.path.exists(os.path.join(d, "DOC.md")), o)
        rc, o, _ = run(d, ["--verify", "DOC.md", "out"])
        check("verify ok", rc == 0, o)
        idx = json.loads(rd(d, "out", "_index.json").decode("utf-8"))
        victim = idx["parts"][2]["file"]
        wr(rd(d, "out", victim) + b"X", d, "out", victim)
        rc, o, _ = run(d, ["--verify", "DOC.md", "out"])
        check("tamper fails", rc == 2 and "첫 차이" in o and victim in o, o)
        check("tamper original stays", rd(d, "DOC.md") == u(DOC))
        rc, o, _ = run(d, ["--verify", "-", "out"])
        check("tamper vs manifest", rc == 2, o)
        # missing part
        os.remove(os.path.join(d, "out", victim))
        rc, o, _ = run(d, ["--verify", "DOC.md", "out"])
        check("missing part", rc == 2 and "파트가 없습니다" in o, o)
        # order comes from the manifest, not from sorting
        rc, o, _ = run(d, ["--verify", "DOC.md", "nonexistent"])
        check("verify no folder", rc == 1, o)


def t_dry():
    with tempfile.TemporaryDirectory() as d:
        wr(u(DOC), d, "DOC.md")
        before = sorted(os.listdir(d))
        rc, o, _ = run(d, ["DOC.md", "--out", "out"])
        check("dry run", rc == 0 and sorted(os.listdir(d)) == before and "드라이런" in o
              and "00-preamble.md" in o and "바이트" in o and "줄" in o, o)
        rc, o, _ = run(d, ["DOC.md", "--out", "out", "--remove-original"])
        check("dry run keeps original", os.path.exists(os.path.join(d, "DOC.md")) and not os.path.exists(os.path.join(d, "out")), o)
        rc, o, _ = run(d, ["DOC.md", "--emit-plan"])
        check("emit plan", rc == 0 and o.startswith("@preamble\t00-preamble.md\n## 1. 개요\t01-1-개요.md"), o)


def t_misc():
    with tempfile.TemporaryDirectory() as d:
        rc, o, _ = run(d, ["nope.md"])
        check("missing src", rc == 1, o)
        wr(u("no headings\n"), d, "H.md")
        rc, o, _ = run(d, ["H.md", "--write"])
        check("no headings", rc == 1 and not os.path.exists(os.path.join(d, "h")), o)
        # keep original by default
        wr(u(DOC), d, "DOC.md")
        rc, o, _ = run(d, ["DOC.md", "--out", "out", "--write"])
        check("keep original", rc == 0 and os.path.exists(os.path.join(d, "DOC.md")) and "원본 유지" in o, o)
        # BOM + CRLF header at offset 0
        wr(b"\xef\xbb\xbf## A\r\nx\r\n## B\r\ny\r\n", d, "B.md")
        rc, o, _ = run(d, ["B.md", "--out", "bout", "--write"])
        check("bom", rc == 0 and rd(d, "bout", "01-a.md") == b"\xef\xbb\xbf## A\r\nx\r\n", o)


def main():
    t_eols()
    t_deep()
    t_fence()
    t_preamble()
    t_dups()
    t_exact()
    t_nonempty()
    t_tamper()
    t_dry()
    t_misc()
    passed = sum(RESULTS)
    failed = len(RESULTS) - passed
    print("%d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
