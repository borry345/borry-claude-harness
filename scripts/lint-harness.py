#!/usr/bin/env python3
"""Lint the harness instruction files.

Usage: python scripts/lint-harness.py [--strict] [root]
       python scripts/lint-harness.py --slugs <file>   (heading line, anchor slug, title)

ERROR  : something is broken (dangling reference, bad frontmatter, mixed line endings,
         a markdown file outside the allowed places, an unlisted skill).
BUDGET : something is growing or drifting (always-read size, history markers, small skills (by characters),
         total skill descriptions, sentences or cited figures duplicated across files,
         two languages mixed in one file).
Exit code is 1 on any ERROR. With --strict, BUDGET findings also fail.

The file-placement rules apply only to the harness repository itself;
in a project where the harness is installed they are skipped.
"""
import glob
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

# Documents every session reads in full. Their combined size is what the budget protects.
MUST_READ = ["CLAUDE.md", "ORCHESTRATION.md", "CODING_GUIDE.md"]
LINE_BUDGET = 200
# HANDOFF.md is not read every session (a start-up notice says when to read it), so it is outside the line budget and the
# date check; it is still a root document with a row in the CLAUDE.md map, and its links and paths are checked.
NOTE_DOC = "HANDOFF.md"
# Documents that live in a project root, not in the harness, so a reference to them is not dangling.
PROJECT_DOCS = {"PRD.md", "SPEC.md", "TECH_SPEC.md", "INCIDENTS.md"}
# Files a project creates for itself; the harness only names them.
PROJECT_PATHS = {".claude/md-allowlist.txt"}
# Harness-only files: install-into-project.sh does not copy them, so outside the harness repo they are expected to be missing.
HARNESS_ONLY_PATHS = {"scripts/install-into-project.sh"}
# The only markdown files the harness root may hold.
ROOT_DOCS = set(MUST_READ) | {NOTE_DOC, "DESIGN_NOTES.md", "README.md", "INCIDENTS.md", "INCIDENTS_SUMMARY.md", "RUN_LOG.md"}
# Root documents that need no row in the CLAUDE.md map (the map itself, and the human-facing readme).
MAP_EXEMPT = {"CLAUDE.md", "README.md"}
REVIEW_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-[\w.]+-r\d+-[\w-]+\.md$")
# A skill whose body (frontmatter excluded) is shorter than this many characters is asked to justify
# being a separate file. Lines are no measure: a skill of 26 long lines can weigh 7 KB.
SMALL_SKILL_CHARS = 1500
# Skill descriptions are loaded into every session, so their total is budgeted (characters).
DESCRIPTION_BUDGET = 2500
# A sentence this long appearing in two files is reported as duplication.
DUPLICATE_MIN_CHARS = 60
# Two paragraphs in different files sharing this many markers (figures, dates, run names) are
# reported as likely saying the same thing, whatever language each is written in.
SHARED_MARKER_MIN = 4
SKIP_DIRS = {".git", "node_modules", ".scratch"}

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
SKILL_REF = re.compile(r"`([a-z][a-z0-9-]+)` 스킬")
SKILL_REF_EN = re.compile(r"`([a-z][a-z0-9-]+)` skill")
# `x` 스킬 "절 이름" (also: 스킬의 "절 이름", several titles joined by "," or "·")
SKILL_SECTION_REF = re.compile(r"`([a-z][a-z0-9-]+)` 스킬(?:의)?\s*((?:\"[^\"]+\"(?:\s*[,·]\s*)?)+)")
PATH_REF = re.compile(r"`((?:\.claude|scripts|reviews)/[^`\s]+)`")
ROOT_DOC_REF = re.compile(r"`([A-Z][A-Z_]*\.md)`")
# A document name followed by quoted section titles, with or without backticks and ".md":
# `ORCHESTRATION.md` "절", ORCHESTRATION "절", `ORCHESTRATION`의 "절".
SECTION_REF = re.compile(r"(?<![\w./-])`?ORCHESTRATION(?:\.md)?`?(?:의)?\s*((?:\"[^\"]+\"(?:\s*[,·]\s*)?)+)")
GUIDE_SECTION_REF = re.compile(r"(?<![\w./-])`?CODING_GUIDE(?:\.md)?`?(?:의)?\s*§(\d+)")
MARKER = re.compile(r"\d{4}-\d{2}-\d{2}|[A-Z]{2,}\d+|\d[\d,.]*\d\s?[%kKM]?|\d\s?%")
LIST_ITEM = re.compile(r"\s*(?:[-*]|\d+[.)])\s")
HANGUL = re.compile(r"[\uac00-\ud7a3]")
LATIN = re.compile(r"[A-Za-z]")
CODE_SPAN = re.compile(r"`[^`]*`")
# "위/아래" pointing at a quoted section name: 위 "X", 아래의 "X", "X" 아래. Word boundaries keep 위험/위치/아래쪽 out.
BOLD_LEAD = re.compile(r"\s*(?:(?:[-*]|\d+[.)]|\|)\s*)?\*\*([^*]+)\*\*")
REL_REF_BEFORE = re.compile(r"(?<![\w])(?:위|아래)(?:의)?\s*[\"“]([^\"”]+)[\"”]")
REL_REF_AFTER = re.compile(r"[\"“]([^\"”]+)[\"”]\s*(?:위|아래)(?![\w])")

MD_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
EXTERNAL = re.compile(r"^(?:https?:|mailto:)", re.I)

errors, budget, notes = [], [], []


def read(path):
    with open(path, "rb") as f:
        raw = f.read()
    return raw, raw.decode("utf-8")


def split_frontmatter(text):
    """Return (fields, body lines); fields is None when there is no --- block."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, lines
    fields = {}
    for n, line in enumerate(lines[1:], 1):
        if line.strip() == "---":
            return fields, lines[n + 1:]
        if ":" in line and not line.startswith(" "):
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
            plain = value.strip()
            if plain[:1] not in ("\"", "'", "[", "{", "|", ">") and (": " in plain or " #" in plain or plain.endswith(":")):
                fields.setdefault("!invalid", []).append(key.strip())
    return None, lines


def posix(path):
    return path.replace("\\", "/")


def check_budget():
    total = 0
    for name in MUST_READ:
        if not os.path.isfile(name):
            errors.append("%s: 필수 읽기 문서가 없다" % name)
            continue
        lines = read(name)[1].splitlines()
        total += len(lines)
        dated = sum(1 for l in lines if DATE.search(l))
        notes.append("%-18s %4d줄, 날짜 표기가 든 줄 %d" % (name, len(lines), dated))
        if dated:
            budget.append("%s: 날짜 표기가 든 줄 %d개 (이력은 커밋 메시지에 둔다)" % (name, dated))
    if total > LINE_BUDGET:
        budget.append("필수 읽기 합계 %d줄 > 상한 %d줄" % (total, LINE_BUDGET))


def check_frontmatter(agents, skills):
    for path in agents:
        fields, _ = split_frontmatter(read(path)[1])
        stem = os.path.splitext(os.path.basename(path))[0]
        if fields is None:
            errors.append("%s: 머리말(--- 블록)이 없다" % posix(path))
            continue
        for key in fields.get("!invalid", []):
            errors.append("%s: 머리말의 %s 값에 따옴표 없이 ': '나 ' #'이 있다 — YAML로 읽히지 않는다. 값을 따옴표로 감싼다" % (posix(path), key))
        if fields.get("name") != stem:
            errors.append("%s: name '%s'이 파일명과 다르다" % (posix(path), fields.get("name")))
        for key in ("description", "tools", "model"):
            if not fields.get(key):
                errors.append("%s: 머리말에 %s가 없다" % (posix(path), key))
    description_total = 0
    for path in skills:
        fields, body = split_frontmatter(read(path)[1])
        stem = os.path.basename(os.path.dirname(path))
        if fields is None:
            errors.append("%s: 머리말(--- 블록)이 없다" % posix(path))
            continue
        for key in fields.get("!invalid", []):
            errors.append("%s: 머리말의 %s 값에 따옴표 없이 ': '나 ' #'이 있다 — YAML로 읽히지 않는다. 값을 따옴표로 감싼다" % (posix(path), key))
        if fields.get("name") != stem:
            errors.append("%s: name '%s'이 폴더명과 다르다" % (posix(path), fields.get("name")))
        if not fields.get("description"):
            errors.append("%s: 머리말에 description이 없다" % posix(path))
        description_total += len(fields.get("description", ""))
        body_chars = len("\n".join(body).strip())
        if body_chars < SMALL_SKILL_CHARS:
            budget.append("%s: 본문 %d자 < %d자 — 별도 파일일 필요가 있는가" % (posix(path), body_chars, SMALL_SKILL_CHARS))
    notes.append("스킬 %d개, description 합계 %d자" % (len(skills), description_total))
    if description_total > DESCRIPTION_BUDGET:
        budget.append("스킬 description 합계 %d자 > 상한 %d자 (매 세션 읽힌다)" % (description_total, DESCRIPTION_BUDGET))


def skill_anchors(skills):
    """skill name -> headings and bold lead-ins of its SKILL.md (a section can be named by either)."""
    found = {}
    for path in skills:
        body = split_frontmatter(read(path)[1])[1]
        text = "\n".join(body)
        found[os.path.basename(os.path.dirname(path))] = [l for l in body if l.startswith("#")] + re.findall(r"\*\*([^*]+)\*\*", text)
    return found


def check_references(scanned, skills, is_harness_repo):
    skill_names = {os.path.basename(os.path.dirname(p)) for p in skills}
    skill_sections = skill_anchors(skills)
    anchors = []
    guide_sections = set()
    if os.path.isfile("ORCHESTRATION.md"):
        # A section is a heading or a bold lead-in ("**title ...**") — both are used as anchors.
        body = read("ORCHESTRATION.md")[1]
        anchors = [l for l in body.splitlines() if l.startswith("#")] + re.findall(r"\*\*([^*]+)\*\*", body)
    if os.path.isfile("CODING_GUIDE.md"):
        for l in read("CODING_GUIDE.md")[1].splitlines():
            m = re.match(r"## (\d+)\.", l)
            if m:
                guide_sections.add(m.group(1))

    seen = {}
    skipped_harness_only = set()
    for path in scanned:
        raw, text = read(path)
        crlf = raw.count(b"\r\n")
        lf = raw.count(b"\n") - crlf
        if crlf and lf:
            errors.append("%s: 줄바꿈이 섞여 있다 (CRLF %d, LF %d)" % (posix(path), crlf, lf))
        for n, line in enumerate(text.splitlines(), 1):
            where = "%s:%d" % (posix(path), n)
            for name in SKILL_REF.findall(line) + SKILL_REF_EN.findall(line):
                if name not in skill_names:
                    errors.append("%s: 없는 스킬 `%s`" % (where, name))
            for name, group in SKILL_SECTION_REF.findall(line):
                for title in re.findall(r"\"([^\"]+)\"", group):
                    if name in skill_sections and not any(title in a for a in skill_sections[name]):
                        errors.append("%s: `%s` 스킬에 없는 절 \"%s\"" % (where, name, title))
            for ref in PATH_REF.findall(line):
                if any(c in ref for c in "*<>{}") or ref.endswith("/") or ref in PROJECT_PATHS:
                    continue
                if not os.path.exists(ref.rstrip(".,)")):
                    if not is_harness_repo and ref.rstrip(".,)") in HARNESS_ONLY_PATHS:
                        skipped_harness_only.add(ref.rstrip(".,)"))
                        continue
                    errors.append("%s: 없는 경로 `%s`" % (where, ref))
            for doc in ROOT_DOC_REF.findall(line):
                if doc not in PROJECT_DOCS and not os.path.isfile(doc):
                    notes.append("%s: 하네스에 없는 문서 이름 `%s` (예시로 든 이름이면 무시)" % (where, doc))
            for group in SECTION_REF.findall(line):
                for title in re.findall(r"\"([^\"]+)\"", group):
                    if not any(title in a for a in anchors):
                        errors.append("%s: ORCHESTRATION.md에 없는 절 \"%s\"" % (where, title))
            for num in GUIDE_SECTION_REF.findall(line):
                if num not in guide_sections:
                    errors.append("%s: CODING_GUIDE.md에 없는 절 §%s" % (where, num))
            key = line.strip().lstrip("-*0123456789. ").strip()
            if len(key) >= DUPLICATE_MIN_CHARS and not key.startswith("|"):
                seen.setdefault(key, []).append(where)

    if skipped_harness_only:
        notes.append("하네스 저장소가 아니라서 설치본에 복사되지 않는 하네스 전용 경로의 존재 검사를 건너뛰었다: %s" % ", ".join(sorted(skipped_harness_only)))
    for key, places in seen.items():
        files = sorted({p.rsplit(":", 1)[0] for p in places})
        if len(files) > 1:
            first = [next(p for p in places if p.startswith(f + ":")) for f in files]
            budget.append("같은 문장이 %d개 파일에 있다: %s — \"%s…\"" % (len(files), ", ".join(first), key[:40]))


def slugify(title):
    """GitHub-style anchor for a heading text (without duplicate suffix)."""
    s = title.strip().lstrip("#").strip()
    s = s.replace("`", "").replace("*", "")
    s = re.sub(r"(?<!\w)_+(.+?)_+(?!\w)", r"\1", s)
    s = s.lower()
    s = "".join(c for c in s if c.isalnum() or c in " -_")
    return s.replace(" ", "-")


def heading_slugs(text):
    """Yield (line number, slug, title) for each heading outside code fences; duplicates get -1, -2."""
    seen = {}
    fenced = False
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = re.match(r"#{1,6}[ \t]+(.*)$", line)
        if not m:
            continue
        title = m.group(1).strip().rstrip("#").strip()
        base = slugify(title)
        count = seen.get(base, 0)
        seen[base] = count + 1
        yield n, (base if count == 0 else "%s-%d" % (base, count)), title


def print_slugs(path):
    for n, slug, title in heading_slugs(read(path)[1]):
        print("%d\t%s\t%s" % (n, slug, title))


def check_heading_dates(scanned):
    """ERROR: a heading outside code fences carrying a date, since the heading becomes a link address."""
    for path in scanned:
        for n, _, title in heading_slugs(read(path)[1]):
            if re.search(r"20\d\d-\d\d-\d\d", title):
                errors.append("%s:%d: 제목에 날짜가 있다 \u2014 제목은 링크 주소가 된다. 이력은 커밋 메시지에 둔다" % (posix(path), n))


def check_links(scanned):
    """ERROR: a relative markdown link whose file or #anchor does not exist. Returns {file: number checked}."""
    cache = {}

    def slugs_of(path):
        if path not in cache:
            cache[path] = {s for _, s, _ in heading_slugs(read(path)[1])}
        return cache[path]

    total = {}
    for path in scanned:
        fenced = False
        base = os.path.dirname(path)
        for n, line in enumerate(read(path)[1].splitlines(), 1):
            if line.strip().startswith("```"):
                fenced = not fenced
                continue
            if fenced:
                continue
            for m in MD_LINK.finditer(CODE_SPAN.sub(" ", line)):
                target = m.group(2)
                if EXTERNAL.match(target):
                    continue
                total[posix(path)] = total.get(posix(path), 0) + 1
                file_part, _, frag = target.partition("#")
                dest = os.path.normpath(os.path.join(base, file_part)) if file_part else path
                where = "%s:%d" % (posix(path), n)
                if not os.path.exists(dest):
                    errors.append("%s: 깨진 링크 \u2014 %s (없는 파일)" % (where, target))
                elif frag and os.path.isfile(dest) and frag not in slugs_of(dest):
                    errors.append("%s: 깨진 링크 \u2014 %s (없는 절 \"%s\")" % (where, target, frag))
    return total


def check_relative_refs(scanned):
    """Notes (not errors): a "위/아래 \"X\"" pointer whose X is no heading or bold lead-in of the same file."""
    for path in scanned:
        lines = read(path)[1].splitlines()
        anchors, hits, fenced = [], [], False
        for n, line in enumerate(lines, 1):
            if line.strip().startswith("```"):
                fenced = not fenced
                continue
            if fenced:
                continue
            if line.startswith("#"):
                anchors.append(line)
            lead = BOLD_LEAD.match(line)
            if lead:
                anchors.append(lead.group(1))
            if line.lstrip().startswith(">"):
                continue
            plain = CODE_SPAN.sub(" ", line)
            if plain.count('"') % 2 or plain.count("“") > plain.count("”"):
                # An opening quote without its closing one: the name wraps onto the next line.
                if n < len(lines) and lines[n].strip() and not lines[n].strip().startswith("```"):
                    plain += " " + CODE_SPAN.sub(" ", lines[n].strip())
            for rx in (REL_REF_BEFORE, REL_REF_AFTER):
                for title in rx.findall(plain):
                    hits.append((n, title.strip()))
        for n, title in hits:
            if title and not any(title in a for a in anchors):
                notes.append("%s:%d: 같은 파일에 없는 절을 \"위/아래\"로 가리킨다 — \"%s\"" % (posix(path), n, title))


def paragraphs(text):
    """Yield (first line number, text) for each paragraph or list item outside frontmatter and code fences."""
    lines = text.splitlines()
    start = 0
    if lines and lines[0].strip() == "---":
        start = next((n + 1 for n in range(1, len(lines)) if lines[n].strip() == "---"), 0)
    block, first, fenced = [], 0, False
    for n in range(start, len(lines)):
        line = lines[n]
        if line.strip().startswith("```"):
            fenced = not fenced
            line = ""
        if fenced or not line.strip() or LIST_ITEM.match(line) or line.startswith("#"):
            if block:
                yield first, " ".join(block)
            block = []
        if not fenced and line.strip():
            if not block:
                first = n + 1
            block.append(line.strip())
    if block:
        yield first, " ".join(block)


def check_shared_markers(scanned):
    """Report paragraphs in different files that cite the same figures, dates and run names."""
    items = []
    for path in scanned:
        for first, text in paragraphs(read(path)[1]):
            marks = {re.sub(r"\s", "", m) for m in MARKER.findall(text)}
            if len(marks) >= SHARED_MARKER_MIN:
                items.append((posix(path), first, marks))
    best = {}
    for i, (path_a, line_a, marks_a) in enumerate(items):
        for path_b, line_b, marks_b in items[i + 1:]:
            if path_a == path_b:
                continue
            shared = marks_a & marks_b
            # Dates alone are weak evidence: two notes written on the same day share them by chance.
            if len(shared) >= SHARED_MARKER_MIN and sum(1 for m in shared if not DATE.fullmatch(m)) >= 2:
                key = (path_a, path_b)
                if key not in best or len(shared) > len(best[key][2]):
                    best[key] = (line_a, line_b, shared)
    for (path_a, path_b), (line_a, line_b, shared) in sorted(best.items(), key=lambda kv: -len(kv[1][2])):
        budget.append("같은 표지 %d개를 가진 문단: %s:%d, %s:%d — %s" % (
            len(shared), path_a, line_a, path_b, line_b, " ".join(sorted(shared)[:8])))


def check_single_language(scanned):
    """A file is written in one language; report paragraphs written in the other one."""
    for path in scanned:
        korean, english = [], []
        for first, text in paragraphs(read(path)[1]):
            prose = CODE_SPAN.sub("", text)
            hangul = len(HANGUL.findall(prose))
            latin = len(LATIN.findall(prose))
            # Korean terms quoted inside an English paragraph do not make it Korean: letters must be mostly Hangul.
            if hangul >= 10 and hangul > latin:
                korean.append(first)
            elif hangul < 3 and latin >= 40:
                english.append(first)
        minority, name = (english, "영어") if len(korean) >= len(english) else (korean, "한국어")
        if minority:
            shown = ", ".join(str(n) for n in minority[:6]) + (" …" if len(minority) > 6 else "")
            budget.append("%s: %s 문단 %d개가 섞여 있다 (줄 %s)" % (posix(path), name, len(minority), shown))


def check_placement(skills):
    """Markdown may live only in the listed places, and every skill and root document needs a map row."""
    for root, dirs, names in os.walk("."):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            if not name.lower().endswith(".md"):
                continue
            rel = posix(os.path.relpath(os.path.join(root, name), "."))
            parts = rel.split("/")
            allowed = (
                (len(parts) == 1 and name in ROOT_DOCS)
                or (len(parts) == 3 and parts[:2] == [".claude", "agents"])
                or (len(parts) == 4 and parts[:2] == [".claude", "skills"] and name == "SKILL.md")
                or (len(parts) == 2 and parts[0] == "reviews" and REVIEW_NAME.match(name))
                or (len(parts) == 3 and parts[0] == "plugins" and name == "README.md")
                or parts == [".claude", "hook-messages.md"]
            )
            if not allowed:
                errors.append("%s: 허용 목록 밖의 md 파일이다" % rel)

    claude_map = read("CLAUDE.md")[1] if os.path.isfile("CLAUDE.md") else ""
    for path in skills:
        name = os.path.basename(os.path.dirname(path))
        if "`%s`" % name not in claude_map:
            errors.append("%s: CLAUDE.md 지도에 없는 스킬이다" % posix(path))
    for doc in sorted(ROOT_DOCS - MAP_EXEMPT):
        if os.path.isfile(doc) and "`%s`" % doc not in claude_map:
            errors.append("%s: CLAUDE.md 지도에 없는 문서다" % doc)


def check_hooks():
    """Every script a settings.json hook calls must exist, and the harness hooks must be wired up."""
    try:
        hooks = json.loads(read(".claude/settings.json")[1]).get("hooks", {})
    except (OSError, ValueError) as error:
        errors.append(".claude/settings.json: 읽지 못했다 (%s)" % error)
        return
    commands = [h.get("command", "") for groups in hooks.values() for g in groups for h in g.get("hooks", [])]
    for command in commands:
        for script in re.findall(r"\$CLAUDE_PROJECT_DIR/([\w./-]+)", command):
            if not os.path.isfile(script):
                errors.append(".claude/settings.json: 훅이 없는 스크립트를 부른다 `%s`" % script)
            elif script.endswith(".py"):
                # A hook script that does not even compile fails silently at run time.
                try:
                    compile(read(script)[1], script, "exec")
                except SyntaxError as error:
                    errors.append("%s:%s: 훅 스크립트 문법 오류 — %s" % (script, error.lineno, error.msg))
    for mode in ("selfcheck", "md-guard", "dispatch-check", "guard", "tool-failure"):
        if not any("harness-hook.py" in c and (" " + mode) in c for c in commands):
            errors.append(".claude/settings.json: `harness-hook.py %s` 훅이 연결돼 있지 않다" % mode)
    # Line endings are not guarded by a hook any more: .gitattributes is the only device.
    try:
        attributes = read(".gitattributes")[1]
    except OSError:
        attributes = None
    if attributes is None:
        errors.append(".gitattributes: 없다 — 줄바꿈 통일은 이 파일 하나가 맡는다 (`* text=auto` 줄이 있어야 한다)")
    elif not any(l.split("#")[0].split() == ["*", "text=auto"] for l in attributes.splitlines()):
        errors.append(".gitattributes: `* text=auto` 줄이 없다 — 줄바꿈 통일은 이 파일 하나가 맡는다")


MESSAGES_FILE = ".claude/hook-messages.md"
HOOK_FILE = "scripts/harness-hook.py"
MESSAGE_CALL = re.compile(r"(?<![\w.])message\((\s*\"[^\"]*\")?")
MESSAGE_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def check_messages():
    """The hook texts: every name the hook code asks for (a literal first argument of message(...)) has a "## name" section in
    .claude/hook-messages.md, no section is unused, each has a "> " description line right under its heading, and names are not repeated."""
    if not os.path.isfile(HOOK_FILE):
        return
    code = read(HOOK_FILE)[1]
    used, nonliteral = set(), 0
    for m in MESSAGE_CALL.finditer(code):
        if m.group(1):
            used.add(m.group(1).strip().strip('"'))
        elif not code[:m.start()].endswith("def "):
            nonliteral += 1
    if nonliteral:
        errors.append("%s: message(...)의 첫 인자가 문자열 리터럴이 아닌 호출이 %d곳 있다 — 문구 이름은 리터럴로만 쓴다(%s와 짝을 검사할 수 없다)" % (HOOK_FILE, nonliteral, MESSAGES_FILE))
    if not os.path.isfile(MESSAGES_FILE):
        errors.append("%s: 없다 — 훅이 내보내는 문구는 이 파일 하나가 맡는다" % MESSAGES_FILE)
        return
    lines = read(MESSAGES_FILE)[1].replace("\r\n", "\n").split("\n")
    names, seen = [], set()
    for i, line in enumerate(lines):
        if not line.startswith("## "):
            continue
        name = line[3:].strip()
        names.append(name)
        if not MESSAGE_NAME.fullmatch(name):
            errors.append("%s:%d: 절 이름 `%s`은 소문자·숫자·하이픈이어야 한다" % (MESSAGES_FILE, i + 1, name))
        if name in seen:
            errors.append("%s:%d: 절 이름 `%s`이 두 번 있다" % (MESSAGES_FILE, i + 1, name))
        seen.add(name)
        rest = [l for l in lines[i + 1:] if l.strip()][:1]
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if not nxt.startswith("> ") or not rest:
            errors.append("%s:%d: `%s` 절 제목 바로 아래에 `> ` 설명 줄(언제 나오는가)이 없다" % (MESSAGES_FILE, i + 1, name))
    for name in sorted(used - seen):
        errors.append("%s: 코드(%s)가 쓰는 문구 `%s`의 절이 없다" % (MESSAGES_FILE, HOOK_FILE, name))
    for name in sorted(seen - used):
        errors.append("%s: `%s` 절을 코드(%s)가 쓰지 않는다 — 지우거나 코드에 쓴다" % (MESSAGES_FILE, name, HOOK_FILE))
    notes.append("훅 문구 %d절 검사 (코드가 쓰는 이름 %d개)" % (len(names), len(used)))


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--slugs":
        print_slugs(sys.argv[2])
        return 0
    args = [a for a in sys.argv[1:] if a != "--strict"]
    strict = "--strict" in sys.argv[1:]
    root = args[0] if args else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    os.chdir(root)
    is_harness_repo = os.path.isfile("scripts/install-into-project.sh")

    agents = sorted(glob.glob(".claude/agents/*.md"))
    skills = sorted(glob.glob(".claude/skills/*/SKILL.md"))
    scanned = [p for p in MUST_READ + [NOTE_DOC] if os.path.isfile(p)] + agents + skills

    check_budget()
    check_frontmatter(agents, skills)
    check_references(scanned, skills, is_harness_repo)
    check_relative_refs(scanned)
    check_heading_dates(scanned)
    link_files = scanned + (["README.md"] if os.path.isfile("README.md") else [])
    counts = check_links(link_files)
    notes.append("링크 %d개 검사 (%s)" % (sum(counts.values()), ", ".join("%s %d" % (k, v) for k, v in sorted(counts.items()))))
    check_shared_markers(scanned)
    check_single_language(scanned)
    check_messages()
    if is_harness_repo:
        check_placement(skills)
        check_hooks()
    else:
        notes.append("하네스 저장소가 아니라서 md 허용 목록·지도 검사를 건너뛰었다")

    for title, items in (("ERROR", errors), ("BUDGET", budget), ("참고", notes)):
        print("[%s] %d건" % (title, len(items)))
        for item in items:
            print("  " + item)
    failed = bool(errors) or (strict and bool(budget))
    print("결과: %s" % ("실패" if failed else "통과"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
