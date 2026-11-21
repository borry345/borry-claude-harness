#!/usr/bin/env python3
"""INCIDENTS.md incident helper: `add` appends one entry, `open` lists unresolved ones.

Only appends; never rewrites existing bytes. Stdlib only.
"""
import argparse
import datetime
import os
import re
import sys

HEADER_RE = re.compile(r"^## #(\d+)\b")
OPEN_STATUSES = ("미분석", "추정", "미해결")
SEP = " — "  # " — "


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
    sub.add_parser("open", help="미분석/추정/미해결 항목 출력")
    args = p.parse_args(argv)
    path = args.file
    if args.cmd == "add":
        return cmd_add(args, path)
    return cmd_open(args, path)


if __name__ == "__main__":
    sys.exit(main())
