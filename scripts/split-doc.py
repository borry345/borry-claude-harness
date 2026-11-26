#!/usr/bin/env python3
"""Split one large Markdown document into a folder of parts by heading, byte-preserving.

The parts concatenated in manifest order equal the original byte for byte; the original
is removed only after the parts are re-read from disk and compared (and only with
--remove-original). Default run is a dry run. Stdlib only; all I/O in bytes.

  python scripts/split-doc.py SPEC.md --out spec --level 2 --deep "## 3."      # dry run
  python scripts/split-doc.py SPEC.md --out spec --level 2 --deep "## 3." --write
  python scripts/split-doc.py --verify SPEC.md spec                              # reassembly check
"""
import argparse
import hashlib
import json
import os
import re
import sys

INDEX_NAME = "_index.json"
PREAMBLE_KEY = "@preamble"
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
HEADING_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)[ \t]*$")
SLUG_MAX = 40


def out(msg):
    sys.stdout.write(msg + "\n")


def fail(msg, code=1):
    out(msg)
    return code


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def count_lines(b):
    n = b.count(b"\n")
    if b and not b.endswith(b"\n"):
        n += 1
    return n


# ---------------------------------------------------------------- parsing

def scan_headings(data):
    """Return [(offset, level, line_text)] for ATX headings outside fenced code blocks.

    Lines are split on b"\\n" only (a trailing CR is ignored for matching), so mixed
    CRLF/LF inputs are handled and offsets index the original bytes exactly.
    Indented code blocks are not recognized.
    """
    heads = []
    fence = None  # (char, length)
    pos = 0
    n = len(data)
    while pos < n:
        nl = data.find(b"\n", pos)
        end = n if nl < 0 else nl + 1
        line = data[pos:end].rstrip(b"\r\n").decode("utf-8", errors="replace")
        if pos == 0:
            line = line.lstrip("﻿")
        m = FENCE_RE.match(line)
        if fence is None:
            if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
                fence = (m.group(1)[0], len(m.group(1)))
            else:
                h = HEADING_RE.match(line)
                if h:
                    heads.append((pos, len(h.group(1)), line.rstrip()))
        elif m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1] and not m.group(2).strip():
            fence = None
        pos = end
    return heads


def heading_title(line):
    t = line.lstrip(" ").lstrip("#").strip()
    return re.sub(r"[ \t]+#+$", "", t).strip()


def parse_deep(spec):
    """'## 3.' or '## 3.:4' -> (prefix, max_level or None)."""
    m = re.match(r"^(.*):([1-6])$", spec)
    if m:
        return m.group(1), int(m.group(2))
    return spec, None


def pick_cuts(heads, level, deeps):
    """Cut = heading whose level == level, or deeper heading inside a matching section."""
    cuts = []
    top = None  # latest heading with level <= `level`
    for off, lv, text in heads:
        if lv <= level:
            top = text.lstrip()
        is_cut = lv == level
        if not is_cut and lv > level and top is not None:
            for prefix, maxlv in deeps:
                if top.startswith(prefix) and lv <= (maxlv or level + 1):
                    is_cut = True
                    break
        if is_cut:
            cuts.append((off, text, None))
    return cuts


def read_plan(path):
    """Plan file: 'heading line<TAB>file name' per line; ';' comments; '@preamble<TAB>name'."""
    entries = []
    text = read_bytes(path).decode("utf-8-sig")
    for raw in text.split("\n"):
        line = raw.rstrip("\r")
        if not line.strip() or line.lstrip().startswith(";"):
            continue
        if "\t" in line:
            key, name = line.rsplit("\t", 1)
            name = name.strip() or None
        else:
            key, name = line, None
        entries.append((key.rstrip(), name))
    return entries


def cuts_from_plan(heads, entries):
    """Each plan heading must match exactly, in document order (next occurrence wins)."""
    cuts = []
    preamble_name = None
    idx = 0
    for key, name in entries:
        if key == PREAMBLE_KEY:
            preamble_name = name
            continue
        found = None
        for j in range(idx, len(heads)):
            if heads[j][2] == key:
                found = j
                break
        if found is None:
            where = "순서가 어긋났거나" if any(h[2] == key for h in heads) else "문서에 없거나"
            raise ValueError("계획의 제목이 %s 정확히 일치하지 않습니다: %s" % (where, key))
        cuts.append((heads[found][0], heads[found][2], name))
        idx = found + 1
    return cuts, preamble_name


# ---------------------------------------------------------------- naming

def slugify(title):
    s = re.sub(r"[^A-Za-z0-9가-힣]+", "-", title.lower()).strip("-")
    s = s[:SLUG_MAX].strip("-")
    return s or "part"


def valid_name(name):
    return (bool(name) and name not in (".", "..") and name != INDEX_NAME
            and not re.search(r'[\\/:*?"<>|\x00-\x1f]', name) and not name.endswith((" ", ".")))


def build_parts(data, cuts, preamble_name):
    """Return list of dicts {file, heading, start, end}; names unique (case-insensitive)."""
    offs = [c[0] for c in cuts]
    parts = []
    if not offs:
        raise ValueError("자를 제목이 하나도 없습니다.")
    if offs[0] > 0:
        parts.append({"heading": "(preamble)", "start": 0, "end": offs[0], "name": preamble_name,
                      "slug": "preamble", "pre": True})
    for i, (off, text, name) in enumerate(cuts):
        end = offs[i + 1] if i + 1 < len(offs) else len(data)
        parts.append({"heading": text, "start": off, "end": end, "name": name,
                      "slug": slugify(heading_title(text)), "pre": False})
    has_pre = bool(parts and parts[0]["pre"])
    last_no = len(parts) - (0 if has_pre else 1) if parts else 0
    width = max(2, len(str(last_no)))
    seen = {}
    for i, p in enumerate(parts):
        no = i if has_pre else i + 1
        if p["name"] is None:
            p["name"] = "%0*d-%s.md" % (width, no, p["slug"])
        if not valid_name(p["name"]):
            raise ValueError("파일 이름으로 쓸 수 없습니다: %r" % p["name"])
        key = p["name"].lower()
        if key in seen:
            raise ValueError("파일 이름이 겹칩니다: %s" % p["name"])
        seen[key] = True
    return [{"file": p["name"], "heading": p["heading"], "start": p["start"], "end": p["end"]}
            for p in parts]


def default_out(src):
    stem = os.path.splitext(os.path.basename(src))[0].lower()
    return os.path.join(os.path.dirname(os.path.abspath(src)), stem)


# ---------------------------------------------------------------- verify

def first_diff(orig, new, order):
    """Describe the first differing byte. `order` = [(file, size)] of the parts as read."""
    n = min(len(orig), len(new))
    i = 0
    while i < n and orig[i] == new[i]:
        i += 1
    line = orig.count(b"\n", 0, i) + 1
    where = ""
    acc = 0
    for f, size in order:
        if i < acc + size:
            where = ", 해당 파트 %s (파트 내 오프셋 %d)" % (f, i - acc)
            break
        acc += size
    return "첫 차이: 바이트 %d(원본 %d번째 줄)%s; 원본 %d바이트, 합친 결과 %d바이트" % (
        i, line, where, len(orig), len(new))


def verify_folder(orig, folder):
    """Reassemble from the manifest order. orig=None checks against the manifest hash.

    Returns (ok, message).
    """
    ipath = os.path.join(folder, INDEX_NAME)
    if not os.path.isfile(ipath):
        return False, "색인 파일이 없습니다: %s" % ipath
    try:
        idx = json.loads(read_bytes(ipath).decode("utf-8"))
        files = [p["file"] for p in idx["parts"]]
    except (ValueError, KeyError, TypeError):
        return False, "색인 파일을 읽을 수 없습니다: %s" % ipath
    chunks = []
    order = []
    for f in files:
        fp = os.path.join(folder, f)
        if os.path.dirname(f) or not os.path.isfile(fp):
            return False, "파트가 없습니다: %s" % f
        b = read_bytes(fp)
        chunks.append(b)
        order.append((f, len(b)))
    new = b"".join(chunks)
    if orig is None:
        h = hashlib.sha256(new).hexdigest()
        if h == idx.get("source_sha256") and len(new) == idx.get("source_size"):
            return True, "합친 결과 %d바이트가 색인의 원본 해시와 일치합니다(원본 파일 대조 없음)" % len(new)
        return False, "합친 결과가 색인의 원본 해시와 다릅니다 (%d바이트 / 색인 %s바이트)" % (
            len(new), idx.get("source_size"))
    if new == orig:
        return True, "합친 결과 %d바이트가 원본과 바이트 단위로 같습니다 (%d개 파트)" % (len(new), len(files))
    return False, first_diff(orig, new, order)


# ---------------------------------------------------------------- commands

def make_plan(args, data):
    heads = scan_headings(data)
    if args.plan:
        try:
            cuts, pre_name = cuts_from_plan(heads, read_plan(args.plan))
        except (ValueError, OSError) as e:
            raise ValueError(str(e))
    else:
        deeps = [parse_deep(d) for d in args.deep]
        cuts, pre_name = pick_cuts(heads, args.level, deeps), None
    return build_parts(data, cuts, pre_name)


def print_plan(parts, data):
    out("계획: %d개 파트 (원본 %d바이트, %d줄)" % (len(parts), len(data), count_lines(data)))
    for i, p in enumerate(parts, 1):
        b = data[p["start"]:p["end"]]
        out("%3d  %s  %d바이트  %d줄  %s" % (i, p["file"], len(b), count_lines(b), p["heading"]))


def cmd_split(args):
    src = args.src
    if not os.path.isfile(src):
        return fail("원본 파일이 없습니다: %s" % src)
    data = read_bytes(src)
    try:
        parts = make_plan(args, data)
    except ValueError as e:
        return fail("%s 아무것도 쓰지 않았습니다." % e)
    if args.emit_plan:
        pre = [p for p in parts if p["heading"] == "(preamble)"]
        if pre:
            out("%s\t%s" % (PREAMBLE_KEY, pre[0]["file"]))
        for p in parts:
            if p["heading"] != "(preamble)":
                out("%s\t%s" % (p["heading"], p["file"]))
        return 0
    print_plan(parts, data)
    target = args.out or default_out(src)
    if not args.write:
        out("드라이런: 아무것도 쓰지 않았습니다. 쓰려면 --write (대상 폴더: %s)" % target)
        return 0

    if os.path.exists(target):
        if not os.path.isdir(target):
            return fail("대상이 폴더가 아닙니다: %s 아무것도 쓰지 않았습니다." % target)
        if os.listdir(target) and not args.force_nonempty:
            return fail("대상 폴더가 비어 있지 않습니다: %s 아무것도 쓰지 않았습니다. "
                        "(덮어쓰려면 --force-nonempty)" % target)
    if os.path.abspath(os.path.dirname(os.path.abspath(src))) == os.path.abspath(target):
        return fail("대상 폴더가 원본과 같은 폴더입니다. 아무것도 쓰지 않았습니다.")
    os.makedirs(target, exist_ok=True)
    for p in parts:
        with open(os.path.join(target, p["file"]), "wb") as f:
            f.write(data[p["start"]:p["end"]])
    index = {
        "version": 1,
        "source": os.path.basename(src),
        "source_size": len(data),
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "parts": [{"file": p["file"], "heading": p["heading"], "bytes": p["end"] - p["start"],
                   "lines": count_lines(data[p["start"]:p["end"]]),
                   "sha256": hashlib.sha256(data[p["start"]:p["end"]]).hexdigest()} for p in parts],
    }
    with open(os.path.join(target, INDEX_NAME), "wb") as f:
        f.write((json.dumps(index, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))

    ok, msg = verify_folder(read_bytes(src), target)
    if not ok:
        out("재조립 검증 실패: " + msg)
        return fail("원본은 지우지 않았습니다. 쓴 파일은 점검용으로 %s 에 남겼습니다." % target, 2)
    out("검증 통과: " + msg)
    out("파트 %d개 + %s 를 %s 에 썼습니다." % (len(parts), INDEX_NAME, target))
    if args.remove_original:
        os.remove(src)
        out("원본 삭제: %s" % src)
    else:
        out("원본 유지: %s (지우려면 --remove-original)" % src)
    return 0


def cmd_verify(orig_path, folder):
    if not os.path.isdir(folder):
        return fail("폴더가 없습니다: %s" % folder)
    if orig_path == "-":
        orig = None
    elif not os.path.isfile(orig_path):
        return fail("원본 파일이 없습니다: %s" % orig_path)
    else:
        orig = read_bytes(orig_path)
    ok, msg = verify_folder(orig, folder)
    if ok:
        out("검증 통과: " + msg)
        return 0
    return fail("검증 실패: " + msg, 2)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(description="마크다운 문서를 제목 단위로 바이트 보존 분할")
    p.add_argument("src", nargs="?", help="분할할 원본 .md")
    p.add_argument("--out", help="대상 폴더 (기본: 원본 옆의 소문자 파일명 폴더)")
    p.add_argument("--level", type=int, default=2, choices=range(1, 7),
                   help="이 단계(#의 개수) 제목에서 자른다 (기본 2)")
    p.add_argument("--deep", action="append", default=[], metavar="PREFIX[:LEVEL]",
                   help="제목 줄이 PREFIX로 시작하는 구역 안에서는 더 깊게도 자른다 "
                        "(기본 level+1, 예: --deep '## 3.' 또는 '## 3.:4'). 여러 번 가능")
    p.add_argument("--plan", help="자를 제목 줄과 파일 이름 목록(제목<TAB>파일명). 있으면 --level/--deep 무시")
    p.add_argument("--emit-plan", action="store_true", help="계획을 --plan 형식으로 출력만 한다")
    p.add_argument("--write", action="store_true", help="실제로 쓴다 (없으면 드라이런)")
    p.add_argument("--remove-original", action="store_true", help="검증 통과 후 원본 삭제")
    p.add_argument("--force-nonempty", action="store_true", help="비어 있지 않은 대상 폴더에도 쓴다")
    p.add_argument("--verify", nargs=2, metavar=("ORIGINAL", "FOLDER"),
                   help="색인 순서로 재조립해 원본과 비교만 한다 (ORIGINAL을 -로 주면 색인의 해시와 비교)")
    args = p.parse_args(argv)
    if args.verify:
        return cmd_verify(args.verify[0], args.verify[1])
    if not args.src:
        p.error("원본 파일 또는 --verify 가 필요합니다")
    return cmd_split(args)


if __name__ == "__main__":
    sys.exit(main())
