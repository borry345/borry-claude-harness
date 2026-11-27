#!/usr/bin/env python3
"""HANDOFF.md helper: the three header cells (written date, read date, writing session) are stamped by this script.

  python scripts/handoff.py status [--file PATH] [--today "YYYY-MM-DD[ HH:MM:SS]"]
  python scripts/handoff.py read [--file PATH] [--today "YYYY-MM-DD[ HH:MM:SS]"]
  python scripts/handoff.py written --session <8 hex> [--file PATH] [--today "YYYY-MM-DD[ HH:MM:SS]"]

The written and read cells are stamped as "YYYY-MM-DD HH:MM:SS" (local time). Notes with a date-only value ("YYYY-MM-DD") are read the
same way. --today (tests only) is stamped as given: a date-only value stays date-only, so only a missing --today stamps the current time.

Only the three header lines are ever rewritten: every other byte (line endings, final newline) is kept, and the
result is verified after writing (the original is restored on a mismatch). scripts/harness-hook.py imports
parse() from this file, so the state rules live here only.
"""
import argparse
import datetime
import os
import re
import sys

LABELS = ("작성 시각:", "읽은 시각:", "쓴 세션:")
OLD_LABELS = ("작성 날짜:", "읽은 날짜:", "쓴 세션:")  # still accepted when reading; a stamped line is rewritten with the new name
NONE_SENTENCE = "아직 인수인계가 없다. 쓰는 때와 양식은 `handoff-writing` 스킬에 있다."
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2})?")
SESSION_RE = re.compile(r"[0-9a-fA-F]{8}")


class Note:
    """Parsed HANDOFF.md. state is one of absent, old-format, none, unstamped, unread, read."""

    def __init__(self):
        self.state = "absent"
        self.written = self.read = self.session = ""
        self.body = ""
        self.line_count = 0
        self.raw = b""
        self.head = None  # index of the first header line in the raw line list


def split_lines(raw):
    return raw.splitlines(keepends=True)


def text_of(line):
    return line.decode("utf-8", errors="replace").rstrip("\r\n")


def parse(path):
    note = Note()
    try:
        with open(path, "rb") as f:
            note.raw = f.read()
    except OSError:
        return note
    lines = split_lines(note.raw)
    note.line_count = len(lines)
    texts = [text_of(l) for l in lines]
    head = next((i for i, t in enumerate(texts) if t.startswith((LABELS[0], OLD_LABELS[0]))), None)
    if (head is None or head + 2 >= len(texts) or not texts[head + 1].startswith((LABELS[1], OLD_LABELS[1]))
            or not texts[head + 2].startswith(LABELS[2])):
        note.state = "old-format"
        return note
    note.head = head
    cells = []
    for k in range(3):
        label = LABELS[k] if texts[head + k].startswith(LABELS[k]) else OLD_LABELS[k]
        cells.append(texts[head + k][len(label):].strip())
    note.written, note.read, note.session = cells
    body = texts[head + 3:]
    while body and not body[0].strip():
        body.pop(0)
    while body and not body[-1].strip():
        body.pop()
    note.body = "\n".join(body)
    if not note.body or note.body.strip() == NONE_SENTENCE:
        note.state = "none"
    elif not note.written:
        note.state = "unstamped"
    elif not note.read:
        note.state = "unread"
    else:
        note.state = "read"
    return note


def fail(message):
    print(message)
    return 1


def valid_date(value):
    """True for "YYYY-MM-DD" and for "YYYY-MM-DD HH:MM:SS" (a real date and a real time of day)."""
    if DATE_RE.fullmatch(value) is None:
        return False
    try:
        datetime.date.fromisoformat(value[:10])
        if len(value) > 10:
            datetime.time.fromisoformat(value[11:])
    except ValueError:
        return False
    return True


def now_string():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def with_cells(note, cells):
    """The file bytes with the three header cells replaced (None keeps a cell's line as it is). Each line keeps its own ending."""
    lines = split_lines(note.raw)
    for k, value in enumerate(cells):
        if value is None:
            continue
        old = lines[note.head + k]
        ending = old[len(old.rstrip(b"\r\n")):]
        lines[note.head + k] = (LABELS[k] + (" " + value if value else "")).encode("utf-8") + ending
    return b"".join(lines)


def outside_header_same(old, new, head):
    a, b = split_lines(old), split_lines(new)
    if len(a) != len(b):
        return False
    keep = range(head, head + 3)
    return all(x == y for i, (x, y) in enumerate(zip(a, b)) if i not in keep)


def write_cells(path, note, cells):
    """Write and verify; restore the original and return False when anything outside the header differs."""
    new = with_cells(note, cells)
    try:
        with open(path, "wb") as f:
            f.write(new)
        with open(path, "rb") as f:
            check = f.read()
        if check != new or not outside_header_same(note.raw, check, note.head):
            raise OSError("verify")
    except OSError:
        try:
            with open(path, "wb") as f:
                f.write(note.raw)
        except OSError:
            pass
        return False
    return True


def cmd_status(note, args):
    print("상태: %s" % note.state)
    print(("작성 시각: " + note.written).rstrip())
    print(("읽은 시각: " + note.read).rstrip())
    print(("쓴 세션: " + note.session).rstrip())
    print("줄 수: %d" % note.line_count)
    return 0


def cmd_read(note, args):
    if note.state in ("none", "absent"):
        print("읽을 인수인계가 없습니다")
        return 0
    if note.state == "old-format":
        print("HANDOFF.md가 옛 형식입니다(작성 시각·읽은 시각·쓴 세션 줄이 없음). 읽을 쪽지가 아닙니다.")
        return 0
    print(note.body)
    print()
    if note.state == "unstamped":
        print("이 쪽지는 작성 시각이 없습니다 — 사용자에게 알리세요. 방금 쓴 쪽지라면 python scripts/handoff.py written --session <목록 id> 를 실행합니다.")
    elif note.state == "read":
        print("이 쪽지는 %s에 이미 읽혔습니다(작성 시각 %s). 현재 진행과 비교해 사용자에게 알리세요." % (note.read, note.written))
    else:
        if not write_cells(args.file, note, [None, args.today, None]):
            return fail("개행·범위 검증 실패. 원본을 복구했습니다. 읽은 시각을 찍지 못했습니다.")
        print("읽은 시각을 찍었습니다(%s). 쓴 세션 %s의 목록을 open_items의 adopt로 이어받고, 시작점과 조심할 것을 계획에 올리세요."
              % (args.today, note.session))
    return 0


def cmd_written(note, args):
    if note.state in ("absent", "old-format"):
        return fail("HANDOFF.md가 없거나 옛 형식입니다 — 새 양식이 아니면 찍을 수 없습니다. 아무것도 쓰지 않았습니다.")
    if note.state == "none":
        return fail("본문이 비어 있습니다 — 본문을 먼저 쓰세요(편집 도구). 아무것도 쓰지 않았습니다.")
    if not args.session or not SESSION_RE.fullmatch(args.session):
        return fail("--session은 8자 16진수여야 합니다. 아무것도 쓰지 않았습니다.")
    if not write_cells(args.file, note, [args.today, "", args.session]):
        return fail("개행·범위 검증 실패. 원본을 복구했습니다.")
    print("작성 시각 %s, 쓴 세션 %s를 찍고 읽은 시각을 비웠습니다 — %s" % (args.today, args.session, os.path.basename(args.file)))
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(description="HANDOFF.md 인수인계 쪽지 도우미")
    p.add_argument("--file", default="HANDOFF.md", help="대상 파일 (기본 HANDOFF.md)")
    p.add_argument("--today", help="YYYY-MM-DD 또는 'YYYY-MM-DD HH:MM:SS' (시험용 날짜·시각 주입, 기본 지금 시각)")
    # The same two options are accepted after the command; a value given there wins, an absent one keeps the first.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--file", default=argparse.SUPPRESS)
    common.add_argument("--today", default=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", parents=[common], help="상태와 세 칸의 값, 줄 수를 출력")
    sub.add_parser("read", parents=[common], help="본문을 출력하고, 읽지 않은 쪽지면 읽은 시각을 찍음")
    w = sub.add_parser("written", parents=[common], help="본문을 쓴 뒤 작성 시각·쓴 세션을 찍고 읽은 시각을 비움")
    w.add_argument("--session", help="쓴 세션 id의 앞 8자")
    args = p.parse_args(argv)
    if args.today is None:
        args.today = now_string()
    elif not valid_date(args.today):
        return fail("--today는 YYYY-MM-DD 또는 'YYYY-MM-DD HH:MM:SS'여야 합니다.")
    note = parse(args.file)
    return {"status": cmd_status, "read": cmd_read, "written": cmd_written}[args.cmd](note, args)


if __name__ == "__main__":
    sys.exit(main())
