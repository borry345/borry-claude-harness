#!/usr/bin/env python3
"""Lint the harness instruction files.

Usage: python scripts/lint-harness.py [--strict] [root]
       python scripts/lint-harness.py --slugs <file>   (heading line, anchor slug, title)

ERROR  : something is broken (dangling reference, bad frontmatter, mixed line endings,
         a markdown file outside the allowed places, an unlisted skill).
BUDGET : something is growing or drifting (always-read size, history markers, small skills with at most one caller,
         total skill descriptions, sentences or cited figures duplicated across files,
         two languages mixed in one file, a name that moved to another file).
Exit code is 1 on any ERROR. With --strict, BUDGET findings also fail.

The file-placement rules and the stale-reference checks (paths, skill and agent names, permission-rule paths, the installer's
copy list, names that moved to another file) apply only to the harness repository itself;
in a project where the harness is installed they are skipped.
"""
import ast
import builtins
import fnmatch
import glob
import io
import json
import keyword
import os
import re
import sys
import tokenize

sys.stdout.reconfigure(encoding="utf-8")

# Documents every session reads in full. Their combined size is what the budget protects.
MUST_READ = ["CLAUDE.md"]
LINE_BUDGET = 200
# HANDOFF.md is not read every session (a start-up notice says when to read it), so it is outside the line budget and the
# date check; it is still a root document, and its links and paths are checked.
NOTE_DOC = "HANDOFF.md"
# Documents that live in a project root, not in the harness, so a reference to them is not dangling.
PROJECT_DOCS = {"PRD.md", "SPEC.md", "TECH_SPEC.md", "INCIDENTS.md"}
# Files a project creates for itself; the harness only names them.
PROJECT_PATHS = {".claude/md-allowlist.txt"}
# Harness-only files: install-into-project.sh does not copy them, so outside the harness repo they are expected to be missing.
HARNESS_ONLY_PATHS = {"scripts/install-into-project.sh"}
# The only markdown files the harness root may hold.
ROOT_DOCS = set(MUST_READ) | {NOTE_DOC, "DESIGN_NOTES.md", "README.md", "INCIDENTS.md", "INCIDENTS_SUMMARY.md", "RUN_LOG.md"}
REVIEW_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-[\w.]+-r\d+-[\w-]+\.md$")
# A skill whose body (frontmatter excluded) is shorter than this many characters AND that has at most one caller is asked
# whether it could live in that caller. A skill is a module: a short one that several places call is rightly separate.
# Lines are no measure: a skill of 26 long lines can weigh 7 KB.
SMALL_SKILL_CHARS = 1500
# Skill descriptions are loaded into every session, so their total is budgeted (characters).
DESCRIPTION_BUDGET = 2500
# A sentence this long appearing in two files is reported as duplication.
DUPLICATE_MIN_CHARS = 60
# Two paragraphs in different files sharing this many markers (figures, dates, run names) are
# reported as likely saying the same thing, whatever language each is written in.
SHARED_MARKER_MIN = 4
SKIP_DIRS = {".git", "node_modules", ".scratch", "OPEN_ITEMS", "logs"}

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
SKILL_REF = re.compile(r"`([a-z][a-z0-9-]+)` 스킬")
SKILL_REF_EN = re.compile(r"`([a-z][a-z0-9-]+)` skill\b")
# `x` 스킬 "절 이름" (also: 스킬의 "절 이름", several titles joined by "," or "·")
SKILL_SECTION_REF = re.compile(r"`([a-z][a-z0-9-]+)` 스킬(?:의)?\s*((?:\"[^\"]+\"(?:\s*[,·]\s*)?)+)")
PATH_REF = re.compile(r"`((?:\.claude|scripts|reviews)/[^`\s]+)`")
ROOT_DOC_REF = re.compile(r"`([A-Z][A-Z_]*\.md)`")
# A document name followed by quoted section titles, with or without backticks and ".md":
# `CLAUDE.md` "절", CLAUDE "절", `CLAUDE`의 "절".
SECTION_REF = re.compile(r"(?<![\w./-])`?CLAUDE(?:\.md)?`?(?:의)?\s*((?:\"[^\"]+\"(?:\s*[,·]\s*)?)+)")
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


def skill_callers(agents, skills):
    """skill name -> files that call it: agent definitions (body or the `skills:` field), other skills' SKILL.md and CLAUDE.md.
    A call is the same pattern the dangling-reference check uses (SKILL_REF / SKILL_REF_EN: a backticked name followed by the word skill). README.md is a catalogue and does not count."""
    callers = {}
    for path in agents + skills + (["CLAUDE.md"] if os.path.isfile("CLAUDE.md") else []):
        text = read(path)[1]
        names = set(SKILL_REF.findall(text) + SKILL_REF_EN.findall(text))
        if path in agents:
            in_field = False
            for line in text.splitlines()[1:]:
                if line.strip() == "---":
                    break
                if line.startswith("skills:"):
                    in_field = True
                    names.update(n for n in re.split(r"[\s,\[\]]+", line.split(":", 1)[1]) if n)
                elif in_field and re.match(r"\s+-\s*\S", line):
                    names.add(line.strip()[1:].strip())
                else:
                    in_field = False
        for name in names:
            if posix(path) != ".claude/skills/%s/SKILL.md" % name:
                callers.setdefault(name, set()).add(posix(path))
    return callers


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
        if fields.get("omitClaudeMd") != "true":
            errors.append("%s: 머리말에 `omitClaudeMd: true`가 없다 — 이 필드가 에이전트에게 CLAUDE.md가 실리는 것을 막는 유일한 장치다" % posix(path))
    description_total = 0
    callers = skill_callers(agents, skills)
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
        called_by = callers.get(stem, set())
        if body_chars < SMALL_SKILL_CHARS and len(called_by) <= 1:
            budget.append("%s: 본문 %d자 < %d자, 부르는 곳 %d곳 — 부르는 곳에 합칠 수 있는가" % (posix(path), body_chars, SMALL_SKILL_CHARS, len(called_by)))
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
    if os.path.isfile("CLAUDE.md"):
        # A section is a heading or a bold lead-in ("**title ...**") — both are used as anchors.
        body = read("CLAUDE.md")[1]
        anchors = [l for l in body.splitlines() if l.startswith("#")] + re.findall(r"\*\*([^*]+)\*\*", body)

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
                        errors.append("%s: CLAUDE.md에 없는 절 \"%s\"" % (where, title))
            key = line.strip().lstrip("-*0123456789. ").strip()
            if len(key) >= DUPLICATE_MIN_CHARS and not key.startswith("|"):
                seen.setdefault(key, []).append(where)

    if skipped_harness_only:
        notes.append("하네스 저장소가 아니라서 설치본에 복사되지 않는 하네스 전용 경로의 존재 검사를 건너뛰었다: %s" % ", ".join(sorted(skipped_harness_only)))
    for key, places in seen.items():
        files = sorted({p.rsplit(":", 1)[0] for p in places})
        # Each agent definition is a standalone system prompt: it does not receive CLAUDE.md (omitClaudeMd: true) and cannot
        # point at another definition, so a rule shared by several agents has to be repeated in each. Only agent-only repeats are skipped.
        if all(f.startswith(".claude/agents/") for f in files):
            continue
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
    """Markdown may live only in the listed places."""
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


AGENT_DENY_RULES = ("Agent(general-purpose)", "Agent(claude)")


HOOKS_FILE = "scripts/harness_hook/modes.py"


def read_hook_modes():
    """The mode names of HOOKS in scripts/harness_hook/modes.py, read as a literal (the hook code is parsed, never run); None when unreadable."""
    try:
        tree = ast.parse(read(HOOKS_FILE)[1])
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "HOOKS" for t in node.targets):
                value = ast.literal_eval(node.value)
                if isinstance(value, (tuple, list)) and value and all(isinstance(e, (tuple, list)) and len(e) == 2 and all(isinstance(x, str) and x for x in e) for e in value):
                    return [e[1] for e in value]
                return None
    except (OSError, SyntaxError, ValueError):
        pass
    return None


DOCS_FILE = "scripts/harness_hook/docs_rules.py"


def read_protected_docs():
    """PROTECTED_DOCS of scripts/harness_hook/docs_rules.py ({kind: tuple of lowercase names}), read as a literal (parsed, never run); None when unreadable."""
    try:
        tree = ast.parse(read(DOCS_FILE)[1])
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PROTECTED_DOCS" for t in node.targets):
                value = ast.literal_eval(node.value)
                if (isinstance(value, dict) and set(value) == {"named", "claude_files", "claude_dirs", "hook_code"}
                        and all(isinstance(v, (tuple, list)) and all(isinstance(x, str) and x for x in v) for v in value.values())):
                    return value
                return None
    except (OSError, SyntaxError, ValueError):
        pass
    return None


def check_protected_rules(permissions):
    """Every entry of the hook's protected list needs an Edit(...) rule in permissions.ask, or the Edit tool changes it without asking.
    Only Edit rules count, in the shapes the list has (case ignored; a hook_code entry ending in / needs Edit(<entry>**), any other Edit(<entry>)); a rule with no list entry is not judged."""
    docs = read_protected_docs()
    if docs is None:
        errors.append("%s: 보호 목록 PROTECTED_DOCS를 읽을 수 없다" % DOCS_FILE)
        return
    ask = permissions.get("ask") if isinstance(permissions, dict) else None
    paths = set()
    for rule in ask if isinstance(ask, list) else []:
        m = re.fullmatch(r"edit\((.*)\)", rule.strip().lower()) if isinstance(rule, str) else None
        if m:
            paths.add(m.group(1).strip())
    wanted = ([(name, {name, "**/" + name}) for name in docs["named"]]
              + [(".claude/" + name, {".claude/" + name}) for name in docs["claude_files"]]
              + [(".claude/%s/**" % name, {".claude/%s/**" % name}) for name in docs["claude_dirs"]]
              + [(rule, {rule}) for rule in (name + "**" if name.endswith("/") else name for name in docs["hook_code"])])
    for doc, shapes in wanted:
        if not paths & shapes:
            errors.append("보호 목록의 %s에 맞는 편집 승인 규칙(Edit)이 .claude/settings.json의 permissions.ask에 없습니다 — 편집 도구가 승인 없이 고칠 수 있습니다." % doc)


def check_hooks():
    """Every script a settings.json hook calls must exist, and the harness hooks must be wired up."""
    try:
        settings = json.loads(read(".claude/settings.json")[1])
        hooks = settings.get("hooks", {})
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
    # The entrance file only picks a mode; the parts in scripts/harness_hook/ hold the code. A part that does not compile makes guard pass silently.
    for part in sorted(glob.glob("scripts/harness_hook/*.py")):
        try:
            compile(read(part)[1], part, "exec")
        except SyntaxError as error:
            errors.append("%s:%s: 훅 부품 문법 오류 — %s" % (part, error.lineno, error.msg))
    hook_modes = read_hook_modes()
    if hook_modes is None:
        errors.append("%s: 훅 목록 HOOKS를 읽을 수 없다" % HOOKS_FILE)
    else:
        entry = read(HOOK_FILE)[1] if os.path.isfile(HOOK_FILE) else ""
        readme = read("README.md")[1] if os.path.isfile("README.md") else ""
        table_lines = [l for l in readme.splitlines() if l.lstrip().startswith("|")]
        for mode in hook_modes:
            if not any("harness-hook.py" in c and (" " + mode) in c for c in commands):
                errors.append(".claude/settings.json: `harness-hook.py %s` 훅이 연결돼 있지 않다" % mode)
            if not re.search(r"\bmode\s*==\s*[\"']%s[\"']" % re.escape(mode), entry):
                errors.append("%s: 훅 목록의 `%s`를 고르는 분기가 없다" % (HOOK_FILE, mode))
            if not any(c.strip() == "`%s`" % mode for l in table_lines for c in l.split("|")):  # a cell that is exactly the backticked mode
                errors.append("README.md: 훅 표에 `%s` 행이 없다" % mode)
    permissions = settings.get("permissions")
    deny = permissions.get("deny") if isinstance(permissions, dict) else None
    for rule in AGENT_DENY_RULES:
        if not isinstance(deny, list) or rule not in deny:
            errors.append(".claude/settings.json: permissions.deny에 `%s`가 없다 — 정의가 없는 범용 에이전트가 CLAUDE.md를 받고 일할 수 있다" % rule)
    check_protected_rules(permissions)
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
HOOK_CODE = "scripts/harness-hook.py와 scripts/harness_hook/"
MESSAGE_CALL = re.compile(r"(?<![\w.])message\((\s*\"[^\"]*\")?")
MESSAGE_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def check_messages():
    """The hook texts: every name the hook code asks for (a literal first argument of message(...)) has a "## name" section in
    .claude/hook-messages.md, no section is unused, each has a "> " description line right under its heading, and names are not repeated."""
    if not os.path.isfile(HOOK_FILE):
        return
    code = read(HOOK_FILE)[1] + "".join(read(part)[1] for part in sorted(glob.glob("scripts/harness_hook/*.py")))  # the entrance and its parts
    used, nonliteral = set(), 0
    for m in MESSAGE_CALL.finditer(code):
        if m.group(1):
            used.add(m.group(1).strip().strip('"'))
        elif not code[:m.start()].endswith("def "):
            nonliteral += 1
    if nonliteral:
        errors.append("%s: message(...)의 첫 인자가 문자열 리터럴이 아닌 호출이 %d곳 있다 — 문구 이름은 리터럴로만 쓴다(%s와 짝을 검사할 수 없다)" % (HOOK_CODE, nonliteral, MESSAGES_FILE))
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
        errors.append("%s: 코드(%s)가 쓰는 문구 `%s`의 절이 없다" % (MESSAGES_FILE, HOOK_CODE, name))
    for name in sorted(seen - used):
        errors.append("%s: `%s` 절을 코드(%s)가 쓰지 않는다 — 지우거나 코드에 쓴다" % (MESSAGES_FILE, name, HOOK_CODE))
    notes.append("훅 문구 %d절 검사 (코드가 쓰는 이름 %d개)" % (len(names), len(used)))


STALE_ROOTS = (".claude", ".claude-plugin", "scripts", "reviews", "plugins")
STALE_PATH = re.compile(r"(?<![\w./~$%-])(?:\./|\$CLAUDE_PROJECT_DIR/|\$\{CLAUDE_PROJECT_DIR\}/)?((?:" + "|".join(re.escape(p) for p in STALE_ROOTS) + r")/[A-Za-z0-9_./*?<>{}$%\[\]-]*)")
STALE_SKILL = [re.compile(r"`([a-z][a-z0-9]*(?:-[a-z0-9]+)*)` ?(?:스킬|skill)"),
               re.compile(r"(?<![\w`/-])([a-z][a-z0-9]*(?:-[a-z0-9]+)+) (?:스킬|skill)(?![\w-])")]
STALE_AGENT = [re.compile(r"`([a-z][a-z0-9]*(?:-[a-z0-9]+)*)` ?(?:에이전트|agent)"),
               re.compile(r"subagent_type[\"']?\s*[:=]\s*[\"']?([A-Za-z][\w-]*)")]
STALE_FILE_RULE = re.compile(r"(Read|Edit|Write|NotebookEdit)\((.*)\)")
STALE_DEF = re.compile(r"^\s*(?:async\s+def|def|class)\s+([A-Za-z_]\w*)", re.M)
STALE_CODE_FILE = re.compile(r"(?<![\w.~$%-])((?:scripts/[\w./-]*|[\w-]+)\.(?:py|sh))(?![\w/])")
STALE_IDENT = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\(|`([a-z][a-z0-9]*_[a-z0-9_]+)`|(?<![\w/.-])([a-z][a-z0-9]*_[a-z0-9_]+)(?![\w/.-])")
# Files whose content is never read by the stale-reference checks: history, and the two documents other tools own.
STALE_UNREAD = {"HANDOFF.md", "INCIDENTS.md", "RUN_LOG.md"}


def gitignored(path, patterns):
    """The last matching line wins: a name pattern matches the whole path or any component, a pattern ending in / any folder."""
    parts = path.rstrip("/").split("/")
    ignored = False
    for p in patterns:
        negated = p.startswith("!")
        p = p.lstrip("!")
        if p.endswith("/"):
            hit = any(fnmatch.fnmatch(part, p[:-1]) for part in parts)
        else:
            hit = fnmatch.fnmatch(path, p) or any(fnmatch.fnmatch(part, p) for part in parts)
        if hit:
            ignored = not negated
    return ignored


def read_loose(path):
    """Text of a file that may not be UTF-8: a broken byte becomes U+FFFD."""
    with open(path, "rb") as f:
        return f.read().decode("utf-8", errors="replace")


def stale_segments(rel, text):
    """Yield (line number, line, kind): kind is "fence" inside a markdown code block, "comment"/"docstring"/"string" in a .py file."""
    if rel.endswith(".py"):
        try:
            tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
        except (tokenize.TokenError, SyntaxError):
            if not os.path.basename(rel).startswith("test-"):
                for n, line in enumerate(text.splitlines(), 1):
                    yield n, line, "code"
            return
        previous = None
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                yield tok.start[0], tok.string, "comment"
            elif tok.type == tokenize.STRING:
                kind = "docstring" if previous in (None, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT) else "string"
                for i, line in enumerate(tok.string.split("\n")):
                    yield tok.start[0] + i, line, kind
            if tok.type not in (tokenize.NL, tokenize.COMMENT):
                previous = tok.type
    elif rel.endswith(".md"):
        fenced = False
        for n, line in enumerate(text.splitlines(), 1):
            if line.strip().startswith("```"):
                fenced = not fenced
                continue
            yield n, line, "fence" if fenced else "text"
    else:
        for n, line in enumerate(text.splitlines(), 1):
            yield n, line, "text"


def check_stale_refs(scanned, skills, agents):
    """Harness repository only. A name or path written in a file that no longer exists (renamed, moved, deleted) is an ERROR:
    paths and skill/agent names in README.md, hook-messages.md, DESIGN_NOTES.md, plugin READMEs and .py/.sh/.json files, the paths in
    settings.json permission rules, a scripts/ entry the installer does not copy. A line naming file P and a name that is defined
    in another file but not in P is a BUDGET finding."""
    files, dirs = set(), set()
    for root, dnames, fnames in os.walk("."):
        dnames[:] = [d for d in dnames if d not in SKIP_DIRS and d != "__pycache__"]
        for d in dnames:
            dirs.add(posix(os.path.relpath(os.path.join(root, d), ".")))
        for name in fnames:
            files.add(posix(os.path.relpath(os.path.join(root, name), ".")))
    ignore = []
    if ".gitignore" in files:
        ignore = [l.strip() for l in read_loose(".gitignore").splitlines() if l.strip() and l.strip()[0] != "#"]
    skill_names = {os.path.basename(os.path.dirname(p)) for p in skills}
    agent_names = {os.path.splitext(os.path.basename(p))[0] for p in agents}
    scanned = {posix(p) for p in scanned}

    def missing(token):
        if token.endswith("/"):
            return token.rstrip("/") not in dirs
        if any(c in token for c in "*?["):
            fixed = []
            for part in token.split("/"):
                if any(c in part for c in "*?["):
                    break
                fixed.append(part)
            if fixed and "/".join(fixed) not in dirs:
                return True
            return not glob.glob(token, recursive=True)
        return token not in files and token not in dirs

    def path_tokens(line, bare=False):
        """Repository paths on a line; Hangul particles and a trailing '\\' (an escaped regular expression) do not make a path.
        bare: a name with neither extension nor slash counts too (the argument of a permission rule)."""
        for m in STALE_PATH.finditer(line):
            token = m.group(1).rstrip(".:,)]}")
            if line[m.end(1):m.end(1) + 1] == "\\" or token in PROJECT_PATHS or gitignored(token, ignore) or any(c in token for c in "<>{}$%"):
                continue
            if not bare and not token.endswith("/") and not os.path.splitext(token)[1] and "*" not in token:
                continue
            yield token

    rule_lines = {}
    settings = ".claude/settings.json"
    if settings in files:
        try:
            permissions = json.loads(read_loose(settings)).get("permissions", {})
        except ValueError:
            permissions = {}
        text_lines = read_loose(settings).splitlines()
        for kind in ("allow", "ask", "deny"):
            rules = permissions.get(kind) if isinstance(permissions, dict) else None
            for rule in rules if isinstance(rules, list) else []:
                if not isinstance(rule, str):
                    continue
                n = next((i for i, l in enumerate(text_lines, 1) if '"%s"' % rule in l), 0)
                m = STALE_FILE_RULE.fullmatch(rule)
                if m:
                    tokens = list(path_tokens(m.group(2), bare=True))
                else:
                    tokens = list(path_tokens(rule))
                rule_lines[n] = True
                for token in tokens:
                    if missing(token):
                        errors.append("%s:%d: 권한 규칙의 경로가 없다 `%s`" % (settings, n, token))

    targets = []
    for rel in sorted(files):
        if rel in STALE_UNREAD or rel.startswith("reviews/") or gitignored(rel, ignore):
            continue
        if (rel in ("README.md", "DESIGN_NOTES.md", ".claude/hook-messages.md") or rel in scanned
                or (rel.startswith("plugins/") and rel.endswith("/README.md")) or rel.endswith((".py", ".sh", ".json"))):
            targets.append(rel)
    texts = {rel: read_loose(rel) for rel in targets}
    defined = {}
    for rel in targets:
        if rel.endswith(".py"):
            for name in STALE_DEF.findall(texts[rel]):
                defined.setdefault(name, set()).add(rel)
    basenames = {}
    for rel in files:
        basenames.setdefault(os.path.basename(rel), []).append(rel)
    known = set(dir(builtins)) | set(keyword.kwlist)

    for rel in targets:
        is_test = os.path.basename(rel).startswith("test-")
        in_table = False
        for n, line, kind in stale_segments(rel, texts[rel]):
            if is_test and kind not in ("comment", "docstring"):
                continue
            where = "%s:%d" % (rel, n)
            if rel not in scanned and not (rel == settings and n in rule_lines):
                for token in path_tokens(line):
                    if missing(token):
                        errors.append("%s: 없는 경로 `%s`" % (where, token))
            if rel not in scanned:
                for rx in STALE_SKILL:
                    for name in rx.findall(line):
                        if len(name) >= 2 and name not in skill_names:
                            errors.append("%s: 없는 스킬 `%s`" % (where, name))
            for rx in STALE_AGENT:
                for name in rx.findall(line):
                    if len(name) >= 2 and name not in agent_names:
                        errors.append("%s: 없는 에이전트 `%s`" % (where, name))
            if kind == "text" and rel.endswith(".md"):
                if line.startswith("|"):
                    cells = [c.strip() for c in line.strip().strip("|").split("|")]
                    if cells[0] in ("스킬", "skill", "Skill"):
                        in_table = True
                    elif in_table:
                        m = re.fullmatch(r"`([a-z][a-z0-9-]+)`", cells[0])
                        if m and m.group(1) not in skill_names:
                            errors.append("%s: 스킬 표에 있는 없는 스킬 `%s`" % (where, m.group(1)))
                else:
                    in_table = False
            if kind != "code" and not rel.endswith(".json"):
                named = set()
                for p in STALE_CODE_FILE.findall(line):
                    if p in files:
                        named.add(p)
                    elif "/" not in p and len(basenames.get(p, [])) == 1:
                        named.add(basenames[p][0])
                if len(named) != 1:
                    continue
                code_file = next(iter(named))
                if code_file == rel or code_file not in texts:
                    continue
                for groups in STALE_IDENT.findall(line):
                    name = next(g for g in groups if g)
                    if len(name) < 5 or name in known or name not in defined or defined[name] <= {code_file}:
                        continue
                    if not re.search(r"\b%s\b" % re.escape(name), texts[code_file]):
                        budget.append("%s: %s에 없는 이름 `%s` — 정의는 %s에 있다" % (where, code_file, name, ", ".join(sorted(defined[name]))))

    installer = [l for l in read_loose("scripts/install-into-project.sh").splitlines() if not l.lstrip().startswith("#")]
    installer_text = "\n".join(installer)
    for entry in sorted({f.split("/")[1] for f in files if f.startswith("scripts/") and f.count("/") >= 1}):
        if entry.startswith("test-") or "scripts/" + entry in HARNESS_ONLY_PATHS:
            continue
        if not re.search(r"(?<![\w.-])%s(?![\w-]|\.\w)" % re.escape(entry), installer_text):
            errors.append("scripts/%s: 설치 스크립트(scripts/install-into-project.sh)가 복사하지 않는다 — 설치본에 빠진다" % entry)
    notes.append("낡은 참조 검사: 파일 %d개 (경로, 스킬·에이전트 이름, 권한 규칙, 설치 목록, 옮겨 간 이름)" % len(targets))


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
        check_stale_refs(scanned, skills, agents)
    else:
        notes.append("하네스 저장소가 아니라서 md 허용 목록 검사를 건너뛰었다")

    for title, items in (("ERROR", errors), ("BUDGET", budget), ("참고", notes)):
        print("[%s] %d건" % (title, len(items)))
        for item in items:
            print("  " + item)
    failed = bool(errors) or (strict and bool(budget))
    print("결과: %s" % ("실패" if failed else "통과"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
