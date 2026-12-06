#!/usr/bin/env python3
"""HANDOFF.md helper: the three header cells (written time, writing session, base commit) are stamped by this script.

  python scripts/handoff.py status [--file PATH] [--today "YYYY-MM-DD[ HH:MM:SS]"]
  python scripts/handoff.py written --session <8 hex> [--file PATH] [--today "YYYY-MM-DD[ HH:MM:SS]"]
  python scripts/handoff.py clear [--file PATH]

The written cell is stamped as "YYYY-MM-DD HH:MM:SS" (local time); the base commit is `git rev-parse HEAD` of the folder that holds the
file. Notes with a date-only value ("YYYY-MM-DD") are read the same way, and so are the older notes whose second header line is the
read-date cell (the read date is ignored; a stamp rewrites the three lines with the current names). --today (tests only) is stamped as
given: a date-only value stays date-only, so only a missing --today stamps the current time. clear puts the body back to the blank-form
sentence and empties the three cells; on an old-format file it replaces the whole file with the blank form (the old content is dropped;
CRLF when the old first line ends with CRLF), and on a missing file it refuses.

Only the three header lines (and, for clear, the body) are ever rewritten (but for clear on an old-format file, see above): every other byte (line endings, final newline) is kept, and the
result is verified after writing (the original is restored on a mismatch). scripts/harness_hook/modes.py (the selfcheck mode) imports parse() and commits_since()
from this file, so the state rules live here only.
"""
import argparse
import datetime
import os
import re
import subprocess
import sys

LABELS = ("작성 시각:", "쓴 세션:", "기준 커밋:")
WRITTEN_LABELS = ("작성 시각:", "작성 날짜:")
READ_LABELS = ("읽은 시각:", "읽은 날짜:")  # the second line of the older three-cell notes: read, and ignored
GIT_TIMEOUT = 3
NONE_SENTENCE = "아직 인수인계가 없다. 쓰는 때와 양식은 `handoff-writing` 스킬에 있다."
BLANK_FORM = "# 세션 인수인계\n\n" + "\n".join(LABELS) + "\n\n" + NONE_SENTENCE + "\n"
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2})?")
SESSION_RE = re.compile(r"[0-9a-fA-F]{8}")
COMMIT_RE = re.compile(r"[0-9a-fA-F]{7,40}")


class Note:
    """Parsed HANDOFF.md. state is one of absent, old-format, none, unstamped, noted. legacy: the header has the read-date line."""

    def __init__(self):
        self.state = "absent"
        self.written = self.session = self.base = ""
        self.legacy = False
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
    head = next((i for i, t in enumerate(texts) if t.startswith(WRITTEN_LABELS)), None)
    if head is None or head + 2 >= len(texts):
        note.state = "old-format"
        return note
    written = texts[head][len(WRITTEN_LABELS[0]):]  # both names are the same length
    second, third = texts[head + 1], texts[head + 2]
    if second.startswith(LABELS[1]) and third.startswith(LABELS[2]):
        session, base = second[len(LABELS[1]):], third[len(LABELS[2]):]
    elif second.startswith(READ_LABELS) and third.startswith(LABELS[1]):
        note.legacy = True
        session, base = third[len(LABELS[1]):], ""
    else:
        note.state = "old-format"
        return note
    note.head = head
    note.written, note.session, note.base = written.strip(), session.strip(), base.strip()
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
    else:
        note.state = "noted"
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


def replace_file(path, old, new, accepted):
    """Write `new`, read it back and keep it when the bytes match and accepted(read_back) is true; otherwise restore `old` and return False."""
    try:
        with open(path, "wb") as f:
            f.write(new)
        with open(path, "rb") as f:
            check = f.read()
        if check != new or not accepted(check):
            raise OSError("verify")
    except OSError:
        try:
            with open(path, "wb") as f:
                f.write(old)
        except OSError:
            pass
        return False
    return True


def write_cells(path, note, cells):
    """Write and verify; restore the original and return False when anything outside the header differs."""
    return replace_file(path, note.raw, with_cells(note, cells), lambda check: outside_header_same(note.raw, check, note.head))


def ending_of(line):
    return line[len(line.rstrip(b"\r\n")):]


def with_cleared(note):
    """The file bytes with the three cells emptied and the body replaced by the blank-form sentence. The lines before the header, the blank
    lines between header and body and the file's final line ending are kept as they are."""
    lines = split_lines(note.raw)
    head_ending = ending_of(lines[note.head]) or b"\n"
    kept = split_lines(with_cells(note, ["", "", ""]))[:note.head + 3]
    rest = lines[note.head + 3:]
    if not ending_of(kept[-1]):  # the file ends right after the header
        kept[-1] += head_ending
    lead = 0
    while lead < len(rest) and not text_of(rest[lead]).strip():
        lead += 1
    gap = rest[:lead] or [head_ending]
    final = ending_of(lines[-1]) if rest else head_ending
    return b"".join(kept + gap) + NONE_SENTENCE.encode("utf-8") + final


def cleared_ok(old, check):
    """True when `check` (the file after clear) is a blank note and everything before its header equals the old file's."""
    note = parse_bytes(check)
    before = b"".join(split_lines(old.raw)[:old.head])
    return note.state == "none" and not (note.written or note.session or note.base) and not note.legacy and check.startswith(before)


def parse_bytes(raw):
    """parse() for bytes that are not (yet) a file: the same rules, through a temporary file."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "note.md")
        with open(path, "wb") as f:
            f.write(raw)
        return parse(path)


def git_output(folder, args, timeout=GIT_TIMEOUT):
    """(returncode, stdout) of `git -C folder args`; (None, "") when git cannot be started, times out or fails to run."""
    try:
        done = subprocess.run(["git", "-C", folder] + args, capture_output=True, timeout=timeout, encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None, ""
    return done.returncode, done.stdout


def head_commit(folder, timeout=GIT_TIMEOUT):
    """The full hash of HEAD in `folder`, or "" when git is missing, the folder is no repository or there is no commit."""
    code, out = git_output(folder, ["rev-parse", "--verify", "-q", "HEAD"], timeout)
    return out.strip() if code == 0 else ""


def commits_since(root, base, written, timeout=GIT_TIMEOUT):
    """(count, why): the commits made after the note was written, counted from its base commit (an ancestor of HEAD) or, when the note
    has none, from its written time; (None, "git") when git cannot answer, (None, "base") when the base is missing, not in this
    repository or not an ancestor of HEAD, or when there is neither base nor written time."""
    if not head_commit(root, timeout):
        return None, "git"
    if base:
        if not COMMIT_RE.fullmatch(base):
            return None, "base"
        code, _ = git_output(root, ["merge-base", "--is-ancestor", base, "HEAD"], timeout)
        if code is None:
            return None, "git"
        if code != 0:
            return None, "base"
        code, out = git_output(root, ["rev-list", "--count", base + "..HEAD"], timeout)
    elif valid_date(written):
        since = written if len(written) > 10 else written + " 00:00:00"
        code, out = git_output(root, ["rev-list", "--count", "--since=" + since, "HEAD"], timeout)
    else:
        return None, "base"
    if code != 0 or not out.strip().isdigit():
        return None, "git"
    return int(out.strip()), ""


def cmd_status(note, args):
    print("상태: %s" % note.state)
    print(("작성 시각: " + note.written).rstrip())
    print(("쓴 세션: " + note.session).rstrip())
    print(("기준 커밋: " + note.base).rstrip())
    print("줄 수: %d" % note.line_count)
    return 0


def cmd_written(note, args):
    if note.state in ("absent", "old-format"):
        return fail("HANDOFF.md가 없거나 옛 형식입니다 — 새 양식이 아니면 찍을 수 없습니다. 아무것도 쓰지 않았습니다.")
    if note.state == "none":
        return fail("본문이 비어 있습니다 — 본문을 먼저 쓰세요(편집 도구). 아무것도 쓰지 않았습니다.")
    if not args.session or not SESSION_RE.fullmatch(args.session):
        return fail("--session은 8자 16진수여야 합니다. 아무것도 쓰지 않았습니다.")
    base = head_commit(os.path.dirname(os.path.abspath(args.file)))
    if not write_cells(args.file, note, [args.today, args.session, base]):
        return fail("개행·범위 검증 실패. 원본을 복구했습니다.")
    print("작성 시각 %s, 쓴 세션 %s, 기준 커밋 %s를 찍었습니다 — %s" % (args.today, args.session, base or "(없음)", os.path.basename(args.file)))
    if not base:
        print("기준 커밋을 찍지 못했습니다(git을 쓸 수 없거나 저장소가 아니거나 커밋이 없음). 칸은 비워 두었습니다.")
    return 0


def cmd_clear(note, args):
    if note.state == "absent":
        return fail("HANDOFF.md가 없습니다 — 비울 수 없습니다. 아무것도 쓰지 않았습니다.")
    if note.state == "old-format":
        form = BLANK_FORM.encode("utf-8")
        if note.raw.split(b"\n", 1)[0].endswith(b"\r"):
            form = form.replace(b"\n", b"\r\n")
        if not replace_file(args.file, note.raw, form, lambda check: parse_bytes(check).state == "none"):
            return fail("검증 실패. 원본을 복구했습니다. 아무것도 바뀌지 않았습니다.")
        print("옛 형식이던 파일을 새 빈 양식으로 바꿨습니다(옛 내용은 지워졌습니다) — %s" % os.path.basename(args.file))
        return 0
    if note.state == "none" and not (note.written or note.session or note.base) and not note.legacy:
        print("이미 비어 있습니다 — 아무것도 쓰지 않았습니다.")
        return 0
    if not replace_file(args.file, note.raw, with_cleared(note), lambda check: cleared_ok(note, check)):
        return fail("검증 실패. 원본을 복구했습니다. 아무것도 바뀌지 않았습니다.")
    print("본문과 세 칸을 비웠습니다 — %s" % os.path.basename(args.file))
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
    w = sub.add_parser("written", parents=[common], help="본문을 쓴 뒤 작성 시각·쓴 세션·기준 커밋(HEAD)을 찍음")
    w.add_argument("--session", help="쓴 세션 id의 앞 8자")
    sub.add_parser("clear", parents=[common], help="본문을 빈 양식 문장으로 되돌리고 세 칸을 비움")
    args = p.parse_args(argv)
    if args.today is None:
        args.today = now_string()
    elif not valid_date(args.today):
        return fail("--today는 YYYY-MM-DD 또는 'YYYY-MM-DD HH:MM:SS'여야 합니다.")
    note = parse(args.file)
    return {"status": cmd_status, "written": cmd_written, "clear": cmd_clear}[args.cmd](note, args)


if __name__ == "__main__":
    sys.exit(main())
