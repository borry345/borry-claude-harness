"""The bodies of the seven modes of harness-hook.py."""
import fnmatch
import json
import os
import re
import sys
import time
from .common import BLOCK_LOG, FAILURE_LOG, GUARDED_TOOLS, MESSAGES, SHELL_TOOLS, append_row, ask_logged, block_logged, call_key, caller_of, guard_repeat, load_state, message, now, project_root, relative, repeat_message, save_state, say, state_path
from .docs_rules import INCIDENTS_DOC, deletes_protected, pm_only_rule, powershell_verdict, reads_old_log, reveals_closed_doc, reveals_handoff, runs_handoff_clear, runs_handoff_script, runs_incidents_write, writes_protected
from .secret_patterns import SECRET, random_lines, redact, value_hits
from .secret_rules import commit_scan, secret_access, shown_path


# Standard document names the harness defines; allowed at the project root.
# The role text is shown when the guard stops a write, so the choice "edit an existing document"
# can be checked against what each document is for.
ROOT_DOCS = {
    "CLAUDE.md": "PM(주 세션)의 규칙 — 세션마다 자동으로 실림",
    "HANDOFF.md": "새 세션이 가장 먼저 읽는 인수인계",
    "DESIGN_NOTES.md": "하네스 다음 버전 후보(확정 아님)",
    "README.md": "사람이 읽는 소개와 사용법",
    "INCIDENTS.md": "장치로 옮기지 못한 실수의 대기열",
    "INCIDENTS_SUMMARY.md": "사고 정리 표 — 검토 때마다 덮어씀",
    "PRD.md": "목표·성공 기준·비목표",
    "SPEC.md": "기능 요구사항과 수용 기준",
    "TECH_SPEC.md": "기술 설계와 구현 계약",
}


DIR_ROLES = {
    "spec/": "SPEC.md를 기능별로 나눈 것",
    "tech/": "TECH_SPEC.md를 절별로 나눈 것",
    "reviews/": "릴리스 교차검증 기록",
    ".scratch/": "이번 작업에서만 쓰는 임시 파일",
    "plugins/": "하네스와 함께 배포하는 플러그인(폴더마다 README.md 하나)",
}


# Folders whose markdown files are owned by an agent, a skill or a procedure.
OPEN_DIRS = ("spec/", "tech/", "reviews/", ".claude/", ".scratch/", "plugins/")


# Project-specific additions: one glob per line, "#" starts a comment that states the document's role.
ALLOWLIST = ".claude/md-allowlist.txt"


def allowlist_entries(root):
    """(glob, role) pairs from the project's allowlist; role is the text after "#"."""
    try:
        with open(os.path.join(root, ALLOWLIST), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    entries = []
    for line in lines:
        pattern, _, role = line.partition("#")
        if pattern.strip():
            entries.append((pattern.strip(), role.strip()))
    return entries


def allowlisted(rel, root):
    return any(fnmatch.fnmatch(rel, pattern) for pattern, _ in allowlist_entries(root))


def existing_roles(root):
    rows = [message("doc-guard-row", name=name, role=role) for name, role in ROOT_DOCS.items() if os.path.isfile(os.path.join(root, name))]
    rows += [message("doc-guard-row", name=name, role=role) for name, role in DIR_ROLES.items() if os.path.isdir(os.path.join(root, name))]
    rows += [message("doc-guard-row", name=pattern, role=role or message("doc-guard-row-norole")) for pattern, role in allowlist_entries(root)]
    return "\n".join(rows) if rows else message("doc-guard-none")


def md_guard(event):
    path = event.get("tool_input", {}).get("file_path") or ""
    if not path.lower().endswith(".md") or os.path.exists(path):
        return 0
    root = project_root()
    rel = relative(path, root)
    if rel is None:
        return 0
    if ("/" not in rel and rel in ROOT_DOCS) or rel.startswith(OPEN_DIRS) or allowlisted(rel, root):
        return 0
    sys.stderr.reconfigure(encoding="utf-8")
    sys.stderr.write(message("doc-guard", rel=rel, allowlist=ALLOWLIST, roles=existing_roles(root)) + "\n")
    return 2


# First line of a prompt that hands implementation work to a subagent (dispatch-implementer skill).
DISPATCH_MARKER = "[구현 디스패치]"


# (block name shown to the PM, words one of which must appear in a "## " heading of the prompt)
DISPATCH_BLOCKS = [
    ("1. 역할과 범위", ("역할",)),
    ("2. 배타적 파일 소유권", ("소유",)),
    ("3. 검증 재현성", ("재현성",)),
    ("4. 결정성", ("결정성",)),
    ("5. 기준선 전달", ("기준선",)),
    ("6. 금지", ("금지",)),
    ("7. 보고 형식", ("보고",)),
    ("8. 읽기 범위", ("읽기 범위", "읽을 문서")),
]


def unmatched_blocks(headings):
    """Names of the blocks left without a heading when each heading may serve one block only."""
    fits = [[i for i, h in enumerate(headings) if any(w in h for w in words)] for _, words in DISPATCH_BLOCKS]
    owner = {}

    def assign(block, seen):
        for h in fits[block]:
            if h in seen:
                continue
            seen.add(h)
            if h not in owner or assign(owner[h], seen):
                owner[h] = block
                return True
        return False

    return [DISPATCH_BLOCKS[b][0] for b in range(len(DISPATCH_BLOCKS)) if not assign(b, set())]


def dispatch_check(event):
    prompt = event.get("tool_input", {}).get("prompt") or ""
    lines = [l.strip() for l in prompt.splitlines() if l.strip()]
    if not lines or not lines[0].startswith(DISPATCH_MARKER):
        return 0
    headings = [l for l in lines if l.startswith("#")]
    missing = unmatched_blocks(headings)
    if not missing:
        return 0
    sys.stderr.reconfigure(encoding="utf-8")
    sys.stderr.write(message("dispatch-missing", missing=", ".join(missing)) + "\n")
    return 2


def tool_failure(event):
    if event.get("tool_name") not in GUARDED_TOOLS:
        return 0
    path = state_path(event)
    state = load_state(path)
    caller, key, uid = caller_of(event), call_key(event), event.get("tool_use_id")
    slot = state.setdefault(caller, {})
    slot["last_attempt"] = slot["last_fail_id"] = uid
    if event.get("is_interrupt"):
        save_state(path, state)
        return 0
    slot["fails"] = slot.get("fails", 0) + 1 if slot.get("key") == key else 1
    slot["key"] = key
    save_state(path, state)
    if slot["fails"] == 2:
        append_row(FAILURE_LOG, [now(), caller, event.get("agent_type") or "", event.get("tool_name"),
                                 redact(json.dumps(event.get("tool_input"), ensure_ascii=False)),
                                 redact(str(event.get("error") or "").split("\n")[0])])
        say("PostToolUseFailure", repeat_message(event, notice=True))
    return 0


def written_texts(tool, inp):
    """The texts a write call puts into a file: Write content, Edit new_string, MultiEdit edits[].new_string. A value that is not text is skipped."""
    if tool == "Write":
        found = [inp.get("content")]
    elif tool == "Edit":
        found = [inp.get("new_string")]
    elif tool == "MultiEdit":
        found = [e.get("new_string") for e in inp.get("edits") or [] if isinstance(e, dict)]
    else:
        found = []
    return [t for t in found if isinstance(t, str)]


def secret_guard(event):
    tool, inp = event.get("tool_name"), event.get("tool_input") or {}
    if tool not in ("Edit", "Write", "MultiEdit"):
        return 0
    path = str(inp.get("file_path") or "")
    shown = shown_path(path)
    if path and SECRET.operand(path):
        return block_logged(event, "secret-file-write", message("secret-file-write", path=shown), shown)
    noted = []
    for text in written_texts(tool, inp):
        hits = value_hits(text)
        if hits:
            line, kind = hits[0]
            return block_logged(event, "secret-write", message("secret-write", rel=shown, line=line, kind=kind), "%s:%d %s" % (shown, line, kind))
        noted += random_lines(text)
    if noted:
        say("PreToolUse", message("secret-notice", notice=True, rel=shown, lines=", ".join(str(n) for n in noted[:5])))
    return 0


def guard(event):
    tool = event.get("tool_name")
    inp = event.get("tool_input") or {}
    if tool not in GUARDED_TOOLS:
        return 0
    found = secret_access(tool, inp)
    if found:
        text = message("secret-read", path=found[1]) if found[0] == "secret-read" else message("secret-file-write", path=found[1])
        return block_logged(event, found[0], text, found[1])
    if reads_old_log(tool, inp):
        return block_logged(event, "old-log", message("old-log"))
    if not event.get("agent_id") and reveals_closed_doc(tool, inp, INCIDENTS_DOC):
        return block_logged(event, "incidents-direct", message("incidents-direct"))
    if event.get("agent_id"):
        rule = pm_only_rule(tool, inp)
        if rule == "incidents":
            return block_logged(event, rule, message("incidents"))
        if rule == "old-log":
            return block_logged(event, rule, message("old-log"))
        if rule:
            return block_logged(event, rule, message("pm-doc"))
    command = str(inp.get("command") or "") if tool in SHELL_TOOLS else ""
    if event.get("agent_id") and runs_handoff_script(command):
        return block_logged(event, "pm-doc", message("pm-doc"))
    if event.get("agent_id") and runs_incidents_write(command):
        return block_logged(event, "incidents-write", message("incidents-write"))
    if writes_protected(command):
        return block_logged(event, "protected-write", message("protected-write"))
    ps_verdict = powershell_verdict(command) if tool == "PowerShell" else None  # the PowerShell tool only: its cmdlets are not the shell parser's commands
    if ps_verdict and ps_verdict[0] == "block":
        return block_logged(event, "protected-powershell", message("protected-powershell"))
    notice = None
    scanned = commit_scan(event, command) if command else None
    if scanned and scanned[0] == "block":
        return block_logged(event, "secret-commit", scanned[1], scanned[2])
    if scanned:
        notice = scanned[1]
    deleted = (deletes_protected(command) if command else None) or (ps_verdict[1] if ps_verdict else None)
    if deleted:  # every block above wins; both roles are asked (the PM-only asks below are for the PM alone)
        return ask_logged(event, "protected-delete-ask", message("protected-delete-ask", notice=True, path=deleted))
    if not event.get("agent_id"):
        if runs_handoff_clear(command):
            return ask_logged(event, "handoff-clear-ask", message("handoff-clear-ask", notice=True))
        if reveals_handoff(tool, inp):
            return ask_logged(event, "handoff-ask", message("handoff-ask", notice=True))
    if notice:
        say("PreToolUse", notice)
    return guard_repeat(event)


# ---- block-report: what the guard blocked and what failed twice, summarised for the PM (no model call) ----
def read_tsv(rel_path, days):
    """Rows of a log (header row and rows older than `days` days skipped); [] when the file is missing or unreadable."""
    try:
        with open(os.path.join(project_root(), rel_path), encoding="utf-8") as f:
            rows = [l.rstrip("\n").split("\t") for l in f if l.strip()]
    except OSError:
        return []
    if rows and rows[0][0] == "time":
        rows = rows[1:]
    if days:
        cutoff = time.time() - days * 86400
        kept = []
        for row in rows:
            try:
                if time.mktime(time.strptime(row[0], "%Y-%m-%dT%H:%M:%S")) >= cutoff:
                    kept.append(row)
            except (ValueError, OverflowError):
                pass
        rows = kept
    return rows


def norm_head(text, words=6):
    """The first words of a command with digits, quoted text and directories folded, so the same habit groups together."""
    t = " ".join(str(text).split())
    t = re.sub(r"^(?:cd\s+\S+\s*(?:&&|;)\s*)+", "", t)
    t = re.sub(r"\"[^\"]*\"|'[^']*'", '"..."', t)
    out = []
    for w in t.split()[:words]:
        if "/" in w or "\\" in w:
            w = ".../" + (re.split(r"[\\/]", w.rstrip("/\\"))[-1] or "")
        out.append(re.sub(r"\d+", "N", w))
    return " ".join(out)


def top_lines(counter, limit, label=lambda k: k):
    return ["  %3d  %s" % (n, label(k)) for k, n in counter.most_common(limit)]


def failure_command(cell):
    """The command or path inside the JSON tool input that tool-failures.tsv stores."""
    try:
        data = json.loads(cell)
    except ValueError:
        return cell
    if isinstance(data, dict):
        return str(data.get("command") or data.get("file_path") or data.get("pattern") or data.get("path") or cell)
    return cell


ASK_RULES = ("handoff-ask", "handoff-clear-ask", "protected-delete-ask")  # rules of BLOCK_LOG that ask the user instead of blocking


def block_report(days):
    import collections
    logged, fails = read_tsv(BLOCK_LOG, days), read_tsv(FAILURE_LOG, days)
    logged = [r + [""] * 7 for r in logged]  # time, session, role, agent_type, tool, rule, detail
    blocks = [r for r in logged if r[5] not in ASK_RULES]
    asks = [r for r in logged if r[5] in ASK_RULES]  # approval requests, not blocks
    sys.stdout.reconfigure(encoding="utf-8")
    if not logged and not fails:
        print("기록 없음 (%s, %s)" % (BLOCK_LOG, FAILURE_LOG))
        return 0
    span = "최근 %d일" % days if days else "전체"
    print("하네스 차단 보고 (%s) - 차단 %d건, 승인 요청 %d건, 반복 실패 %d건" % (span, len(blocks), len(asks), len(fails)))
    rows = blocks
    if rows:
        print("[규칙별]")
        print("\n".join(top_lines(collections.Counter(r[5] for r in rows), 8)))
        print("[역할/에이전트 유형별]")
        print("\n".join(top_lines(collections.Counter(r[2] + (":" + r[3] if r[3] else "") for r in rows), 8)))
        print("[도구별]")
        print("\n".join(top_lines(collections.Counter(r[4] for r in rows), 6)))
        print("[자주 반복된 명령 머리 상위 8] (건수, 규칙, 머리)")
        heads = collections.Counter((r[5], norm_head(r[6])) for r in rows)
        print("\n".join(top_lines(heads, 8, lambda k: "%s  %s" % k)))
    if asks:
        print("[승인 요청 - 규칙별]")
        print("\n".join(top_lines(collections.Counter(r[5] for r in asks), 4)))
    frows = [r + [""] * 6 for r in fails]  # time, caller, agent_type, tool, input, error
    if frows:
        print("[반복 실패 - 도구별]")
        print("\n".join(top_lines(collections.Counter(r[3] for r in frows), 6)))
        print("[반복 실패 - 자주 반복된 명령 머리 상위 8]")
        print("\n".join(top_lines(collections.Counter(norm_head(failure_command(r[4])) for r in frows), 8)))
        print("[반복 실패 - 첫 오류 줄 상위 5]")
        print("\n".join(top_lines(collections.Counter(re.sub(r"\d+", "N", r[5])[:80] for r in frows), 5)))
    return 0


# Plugins the harness ships (plugins/). (name, what is missing without it, how the installer turns it on, required)
# open-items is enabled per project by the installer.
PLUGINS = (
    ("open-items", lambda: message("session-plugin-open-items-missing", notice=True), "claude plugin install open-items@borry-claude-harness --scope local", True),
)


def read_json_object(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def plugin_state(name, files):
    """True / False / None (unknown) for "is plugin `name` enabled here". `files` are settings files in priority order
    (project local, project, user); the first one with an enabledPlugins entry for the name (before the "@", any
    marketplace) decides, an explicit false meaning off. A file that exists but cannot be read as a JSON object makes
    the answer unknown unless an earlier file already decided: a broken file is not a reason to warn."""
    unknown = False
    for path in files:
        if not os.path.exists(path):
            continue
        data = read_json_object(path)
        if data is None:
            unknown = True
            continue
        entries = data.get("enabledPlugins")
        values = [v for k, v in entries.items() if isinstance(v, bool) and str(k).split("@")[0] == name] if isinstance(entries, dict) else []
        if values:
            return any(values)
    return None if unknown else False


def plugin_warnings():
    """One line per harness plugin that settings do not enable for this project. Enabled means: true in the project's
    .claude/settings.local.json (what the installer writes with --scope local), in its .claude/settings.json, or in the
    user settings (CLAUDE_CONFIG_DIR, else ~/.claude/settings.json). The global installed_plugins.json is not read: it
    records installs for every project, so it cannot say whether the plugin is on here. A --plugin-dir session leaves no
    trace in settings, hence the note in each line."""
    config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    root = project_root()
    files = [os.path.join(root, ".claude", "settings.local.json"), os.path.join(root, ".claude", "settings.json"),
             os.path.join(config, "settings.json")]
    lines = []
    for name, missing, command, required in PLUGINS:
        if plugin_state(name, files) is not False:
            continue
        note = message("session-plugin-note", notice=True)
        if required:
            lines.append(message("session-plugin-off-required", notice=True, name=name, missing=missing(), command=command, note=note))
        else:
            lines.append(message("session-plugin-off-optional", notice=True, name=name, missing=missing(), note=note))
    return lines


HANDOFF_FILE = "HANDOFF.md"


HANDOFF_MAX_LINES = 24


def load_handoff():
    """scripts/handoff.py (one folder above this file), loaded by path (the state rules live there only). Raises when it cannot be loaded."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("harness_handoff", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "handoff.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def handoff_note(root):
    return load_handoff().parse(os.path.join(root, HANDOFF_FILE))


INCIDENTS_FILE = "INCIDENTS.md"


INCIDENTS_SHOWN = 8


def load_incidents():
    """scripts/incidents.py (one folder above this file), loaded by path (the rules for an open entry live there only). Raises when it cannot be loaded."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("harness_incidents", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "incidents.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def incidents_notices(root):
    """Lines for the incident queue: a count line, one line per open entry (most repeated first, then by number; eight shown, then
    "… 외 N건"), and a separate line for old-format entries. Empty when nothing is open."""
    entries = list(load_incidents().open_entries(os.path.join(root, INCIDENTS_FILE)))
    new = [(int(n), str(title), int(count)) for n, title, count in entries if count is not None]
    old = [e for e in entries if e[2] is None]
    lines = []
    if new:
        new.sort(key=lambda e: (-e[2], e[0]))
        again = sum(1 for e in new if e[2] >= 2)
        lines.append(message("session-incidents-count", notice=True, count=len(new),
                             again=message("session-incidents-again", notice=True, n=again) if again else ""))
        lines += [message("session-incidents-row", notice=True, num=num, title=title, times=times) for num, title, times in new[:INCIDENTS_SHOWN]]
        if len(new) > INCIDENTS_SHOWN:
            lines.append(message("session-incidents-more", notice=True, rest=len(new) - INCIDENTS_SHOWN))
    if old:
        lines.append(message("session-incidents-old", notice=True, count=len(old)))
    return lines


def stdin_event():
    """The SessionStart payload from stdin; {} when stdin is empty, not UTF-8, not JSON or not an object. Never raises."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return {}
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        return event if isinstance(event, dict) else {}
    except Exception:
        return {}


def commit_phrase(module, root, note):
    """The {commits} phrase of the note line. A handoff.py without commits_since (an older copy next to a newer hook) gives "unknown"."""
    count, why = module.commits_since(root, note.base, note.written) if hasattr(module, "commits_since") else (None, "git")
    if count is not None:
        return message("session-handoff-commits", notice=True, n=count)
    reason = message("session-handoff-why-base", notice=True) if why == "base" else message("session-handoff-why-git", notice=True)
    return message("session-handoff-commits-unknown", notice=True, why=reason)


def handoff_notices(root, start_event):
    """One line for the note (written time, writing session, commits since); never the body, and the file is never written. Skipped when
    the writing session itself resumes or continues after compaction. A line more for no written time, an old format, or a note over
    the advised size."""
    module = load_handoff()
    note = module.parse(os.path.join(root, HANDOFF_FILE))
    lines = []
    if note.state == "noted":
        same = str(start_event.get("session_id") or "")[:8].lower() == note.session.lower()
        if not (same and start_event.get("source") in ("resume", "compact")):
            lines.append(message("session-handoff-note", notice=True, written=note.written, session=note.session,
                                 commits=commit_phrase(module, root, note)))
    elif note.state == "unstamped":
        lines.append(message("session-handoff-unstamped", notice=True))
    elif note.state == "old-format":
        lines.append(message("session-handoff-old-format", notice=True))
    if note.line_count > HANDOFF_MAX_LINES:
        lines.append(message("session-handoff-long", notice=True, file=HANDOFF_FILE, count=note.line_count, max=HANDOFF_MAX_LINES))
    return lines


AGENT_DENY_RULES = ("Agent(general-purpose)", "Agent(claude)")

# The hooks settings.json wires, as (event, mode): the one list. scripts/lint-harness.py reads it with ast.literal_eval (keep it a pure literal)
# and checks that settings.json, the entrance file's branches and the README table each have every mode.
HOOKS = (("SessionStart", "selfcheck"),
         ("PreToolUse", "md-guard"),
         ("PreToolUse", "secret-guard"),
         ("PreToolUse", "dispatch-check"),
         ("PreToolUse", "guard"),
         ("PostToolUseFailure", "tool-failure"))


def hook_label(mode):
    """The feature that stays off while the hook is missing (the {label} of session-hook-missing); a mode without a text names itself."""
    if mode == "md-guard":
        return message("session-label-md-guard", notice=True)
    if mode == "secret-guard":
        return message("session-label-secret-guard", notice=True)
    if mode == "dispatch-check":
        return message("session-label-dispatch-check", notice=True)
    if mode == "guard":
        return message("session-label-guard", notice=True)
    if mode == "tool-failure":
        return message("session-label-tool-failure", notice=True)
    return mode


def selfcheck():
    """Print one line per problem; print nothing when the hooks are in place and the plugins are installed."""
    sys.stdout.reconfigure(encoding="utf-8")
    start_event = stdin_event()
    root = project_root()
    try:
        with open(os.path.join(root, ".claude", "settings.json"), encoding="utf-8") as f:
            settings = json.load(f)
        hooks = settings.get("hooks", {})
    except (OSError, ValueError) as error:
        print(message("session-settings-unreadable", notice=True, error=error))
        hooks = None
    for event, mode in HOOKS if hooks is not None else ():
        if mode == "selfcheck":  # the session-start hook cannot warn about itself missing: it would not have run
            continue
        commands = [h.get("command", "") for group in hooks.get(event, []) for h in group.get("hooks", [])]
        if not any("harness-hook.py" in c and c.split()[-1:] == [mode] for c in commands):
            print(message("session-hook-missing", notice=True, event=event, mode=mode, label=hook_label(mode)))
    if hooks is not None:
        permissions = settings.get("permissions")
        deny = permissions.get("deny") if isinstance(permissions, dict) else None
        for rule in AGENT_DENY_RULES:
            if not isinstance(deny, list) or rule not in deny:
                print(message("session-deny-missing", notice=True, rule=rule))
    if not os.path.isfile(os.path.join(root, MESSAGES)):  # the one text kept in code: it must show when the file is missing
        print("하네스 훅 경고: %s가 없습니다 — 훅이 막을 때 이유 대신 짧은 기본 문구만 나옵니다. 하네스 저장소의 같은 파일을 복사해 두면 해소됩니다." % MESSAGES)
    try:
        for line in plugin_warnings():
            print(line)
    except Exception:  # an unreadable record is not a problem to report
        pass
    try:
        for line in handoff_notices(root, start_event):
            print(line)
    except Exception:  # handoff.py missing or broken: stay silent
        pass
    try:
        for line in incidents_notices(root):
            print(line)
    except Exception:  # incidents.py missing, without open_entries or broken: stay silent
        pass
    return 0
