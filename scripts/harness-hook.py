#!/usr/bin/env python3
"""Claude Code hooks for the harness. Wired up in .claude/settings.json.

  python scripts/harness-hook.py md-guard   (PreToolUse, matcher Edit|Write)
  python scripts/harness-hook.py dispatch-check  (PreToolUse, matcher Agent)
  python scripts/harness-hook.py selfcheck  (SessionStart)
  python scripts/harness-hook.py guard      (PreToolUse, matcher Read|Grep|Glob|Bash)
  python scripts/harness-hook.py tool-failure  (PostToolUseFailure, matcher Read|Grep|Glob|Bash)
  python scripts/harness-hook.py agent-done (PostToolUse, matcher Agent)
  python scripts/harness-hook.py agent-stop (SubagentStop)
  python scripts/harness-hook.py agent-notify (UserPromptSubmit)
  python scripts/harness-hook.py stop-check (Stop)

md-guard stops the creation of a new markdown file outside the known places and asks for a
decision (edit an existing document, register a new one, or skip). It never blocks edits to
a file that already exists. Line endings are not handled by a hook: .gitattributes (* text=auto) unifies them
inside the repository. dispatch-check reads the prompt of an
Agent call that starts with the implementation-dispatch marker and stops the call when one of
the eight blocks of the dispatch-implementer skill is missing. selfcheck prints a warning into the session
when the hooks above are not wired up; the shell command that calls it prints its own warning
when python itself is missing, since in that case none of these hooks can run.

guard is one spawn for three checks: a subagent reading INCIDENTS.md or anyone reading the old RUN_LOG.md, an interpreter writing an instruction
document, and a third identical attempt after two failures (state in a per-session file in the temp dir).
dispatch-check also appends to logs/dispatch.tsv; agent-done and agent-stop add the completion rows;
agent-notify adds tokens and duration of finished background agents from their task-notification.

stop-check sends the model back once when its final reply asks the user to decide something and the turn did not record
it (open_items ask or AskUserQuestion); a small model judges the reply. agent-notify also carries the one-line fallback
for the next prompt when that did not help.

Exit code 2 blocks the tool call and sends stderr to the model. Any internal error exits 0:
a broken hook must not stop work.
"""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

# Standard document names the harness defines; allowed at the project root.
# The role text is shown when the guard stops a write, so the choice "edit an existing document"
# can be checked against what each document is for.
ROOT_DOCS = {
    "CLAUDE.md": "어떤 내용이 어느 문서에 있는지 가리키는 지도",
    "HANDOFF.md": "새 세션이 가장 먼저 읽는 인수인계",
    "ORCHESTRATION.md": "PM과 에이전트의 역할·권한·정책",
    "CODING_GUIDE.md": "만들어지는 코드가 지킬 규칙",
    "DESIGN_NOTES.md": "하네스 다음 버전 후보(확정 아님)",
    "README.md": "사람이 읽는 소개와 사용법",
    "CHANGELOG.md": "버전별 변경 내용",
    "INCIDENTS.md": "사고 기록 — 사고, 원인, 해결",
    "DECISIONS.md": "결정의 현재 상태와 이유(주제별)",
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

MD_MESSAGE = """md 가드: 등록되지 않은 위치에 새 md 파일을 만들려고 했습니다: {rel}
만들기 전에 셋 중 하나를 고르세요.
 1) 수정 — 이 내용의 역할을 이미 맡은 문서가 있으면 그 문서를 고칩니다(새 파일을 만들지 않습니다).
 2) 생성 — 어느 기존 문서도 맡지 않은 새 역할이고 다음 세션에도 읽힐 문서라면, {allowlist}에
    "경로  # 이 문서의 역할 한 줄"을 추가한 뒤 다시 만듭니다. 역할을 한 줄로 쓸 수 없으면 1)이나 3)입니다.
 3) 생략 — 이번 작업에서만 쓰는 메모·계획·체크리스트라면 만들지 않거나 .scratch/ 아래에 둡니다.
하위 에이전트라면 직접 등록하지 말고, 무엇을 왜 만들려 했는지 PM에게 보고하세요.
등록 파일의 수정은 사용자 승인을 거칩니다.

지금 있는 문서와 역할 — 1)에 해당하는지 여기서 먼저 찾으세요:
{roles}"""


def read_event():
    # Windows gives hooks a cp949 stdin by default; the payload is UTF-8.
    return json.loads(sys.stdin.buffer.read().decode("utf-8"))


def project_root():
    return os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def relative(path, root):
    """Path relative to the project with forward slashes, or None when it is outside the project."""
    try:
        rel = os.path.relpath(os.path.abspath(path), root)
    except ValueError:
        return None
    rel = rel.replace("\\", "/")
    return None if rel.startswith("../") or rel == ".." else rel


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
    rows = ["  %s — %s" % (name, role) for name, role in ROOT_DOCS.items() if os.path.isfile(os.path.join(root, name))]
    rows += ["  %s — %s" % (name, role) for name, role in DIR_ROLES.items() if os.path.isdir(os.path.join(root, name))]
    rows += ["  %s — %s" % (pattern, role or "(역할이 적혀 있지 않음)") for pattern, role in allowlist_entries(root)]
    return "\n".join(rows) if rows else "  (아직 없음)"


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
    sys.stderr.write(MD_MESSAGE.format(rel=rel, allowlist=ALLOWLIST, roles=existing_roles(root)) + "\n")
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
    sys.stderr.write(
        "디스패치 검사: 구현 지시서에 다음 블록의 제목(## …)이 없습니다: %s" % ", ".join(missing) + "\n"
        "dispatch-implementer 스킬의 여덟 블록을 전부 넣으세요. 해당이 없는 블록도 제목은 두고 '해당 없음 — 이유'를 적습니다.\n")
    return 2


# ---- logs, per-session state, guard (F1-F3) ----
DISPATCH_LOG = "logs/dispatch.tsv"
FAILURE_LOG = "logs/tool-failures.tsv"
# dispatch.tsv columns (no header row, append-only):
# time, event, agent_id, subagent_type, model, description, attempt, background, tokens, duration_ms, tool_uses
# tool-failures.tsv columns: time, caller, agent_type, tool, input, error_first_line
GUARDED_TOOLS = ("Read", "Grep", "Glob", "Bash")
# Instruction documents no script may write (matched case-insensitively, either slash, in a Bash command).
PROTECTED_PATTERNS = (
    r"(?<![\w.-])(?:claude|handoff|orchestration|coding_guide)\.md\b",
    r"\.claude/(?:agents|skills)/",
    r"\.claude/settings\.json\b",
)
# An interpreter running inline code (-c/-e/-Command) or a heredoc, or a shell with -c.
INTERPRETER_PATTERNS = (
    r"(?<![\w.-])(?:python3?|py|node|perl|ruby|powershell|pwsh)(?:\.exe)?\s+(?:[^\n;&|]*?\s)?-(?:c|e|command|encodedcommand)\b",
    r"(?<![\w.-])(?:python3?|py|node|perl|ruby|powershell|pwsh)(?:\.exe)?\b[^\n;&|]*<<",
    r"(?<![\w.-])(?:sh|bash)(?:\.exe)?\s+(?:-\w+\s+)*-c\b",
)
# The hook message is the rule: these sentences are not repeated in the documents.
MSG_REPEAT_MAIN = "같은 호출이 2회 연속 실패했습니다 — 다시 시도하지 말고 원인을 사용자에게 보고하세요"
MSG_REPEAT_SUB = "같은 호출이 2회 연속 실패했습니다 — 다시 시도하거나 명령을 바꿔 우회하지 말고, 두 실패의 출력을 근거로 BLOCKED로 보고하세요"
MSG_RUNLOG = "INCIDENTS.md는 PM 전용입니다 — 필요한 내용은 PM에게 요청하세요"
MSG_OLDLOG = "RUN_LOG.md는 2026-11-21 이전의 실행 기록이라 읽지 않습니다 — 사고는 INCIDENTS.md, 결정은 DECISIONS.md를 보세요\n옛 항목이 꼭 필요하면 사용자에게 그 부분을 요청하세요"
MSG_PMDOC = "이 문서는 PM용이라 하위 에이전트는 읽지 않습니다 — 호출한 쪽의 지시와 자기 정의 파일을 따르세요\n꼭 필요한 내용이 있으면 보고에 적어 PM에게 요청하세요"
# Documents a subagent may not read (lowercase name -> block message); the PM may. The old log is listed too
# (a subagent is blocked by the broad name match); the PM is blocked from it by reads_old_log below.
PM_ONLY_DOCS = {"incidents.md": MSG_RUNLOG, "run_log.md": MSG_OLDLOG, "handoff.md": MSG_PMDOC, "orchestration.md": MSG_PMDOC}
# The old log is closed to everyone: lowercase name, and the commands that print file content.
OLD_LOG = "run_log.md"
CONTENT_READERS = {"cat", "head", "tail", "less", "more", "type", "sed", "awk", "grep", "egrep", "fgrep", "rg", "findstr",
                   "get-content", "gc", "select-string", "tac", "nl", "python", "python3", "py", "node"}
# git subcommands that print content, unless one of these flags limits the output to names or counts.
GIT_CONTENT_CMDS = {"diff", "show", "blame", "log"}
GIT_NO_CONTENT_FLAGS = {"--stat", "--numstat", "--shortstat", "--name-only", "--name-status", "--check", "--summary", "-s", "--oneline"}
MSG_PROTECTED = "지시 문서는 스크립트로 고칠 수 없습니다 — doc_gate로 제안하세요"
MSG_ATTEMPT = "같은 대상 %d회차 호출입니다 — 멈추고 사용자에게 판단을 요청하세요(하위 에이전트는 사용자에게 물을 수 없습니다)"


def repeat_message(event):
    return MSG_REPEAT_SUB if event.get("agent_id") else MSG_REPEAT_MAIN


def clean(value, limit=200):
    """One TSV-safe line: tabs and line breaks flattened, cut at limit."""
    text = " ".join(str(value if value is not None else "").split())
    return text[:limit]


def now():
    import time
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def append_row(rel_path, cells):
    path = os.path.join(project_root(), rel_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "ab") as f:
        f.write(("\t".join(clean(c) for c in cells) + "\n").encode("utf-8"))


def say(event_name, text):
    """Non-blocking message to the model: documented hookSpecificOutput.additionalContext on stdout, exit 0."""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}}, ensure_ascii=False) + "\n")


def block(text):
    sys.stderr.reconfigure(encoding="utf-8")
    sys.stderr.write(text + "\n")
    return 2


def state_path(event):
    import tempfile
    sid = "".join(c for c in str(event.get("session_id") or "nosession") if c.isalnum() or c in "-_")[:80]
    return os.path.join(tempfile.gettempdir(), "harness-hook-%s.json" % sid)


def load_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(path, state):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, path)


def caller_of(event):
    return event.get("agent_id") or "main"


def call_key(event):
    return "%s|%s" % (event.get("tool_name"), json.dumps(event.get("tool_input"), sort_keys=True, ensure_ascii=False))


# Streak rule (per caller): a failure of the same key as the previous failure adds 1, any other failure restarts at 1.
# The streak is cleared at the caller's next guarded call when (a) that call is a different call, or (b) the previous
# guarded call did not fail (its tool_use_id has no failure event, i.e. it succeeded). The guard sees only
# Read|Grep|Glob|Bash, so only those tools take part.
def guard_repeat(event):
    path = state_path(event)
    if not os.path.exists(path):  # no failure was ever recorded in this session: nothing to do
        return 0
    state = load_state(path)
    caller, key, uid = caller_of(event), call_key(event), event.get("tool_use_id")
    slot = state.get(caller)
    if not slot:
        return 0
    if slot.get("last_attempt") and slot["last_attempt"] != slot.get("last_fail_id"):
        slot["fails"] = 0  # the previous call succeeded
    if slot.get("fails", 0) >= 2 and slot.get("key") == key:
        slot["last_attempt"] = slot["last_fail_id"] = uid  # a blocked attempt keeps the streak
        save_state(path, state)
        return block(repeat_message(event))
    if slot.get("key") != key:
        slot["fails"] = 0
    slot["last_attempt"] = uid
    save_state(path, state)
    return 0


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
                                 json.dumps(event.get("tool_input"), ensure_ascii=False),
                                 str(event.get("error") or "").split("\n")[0]])
        say("PostToolUseFailure", repeat_message(event))
    return 0


def pm_only_message(tool, inp):
    """Message for the first PM-only document the call names, else None."""
    for name, msg in PM_ONLY_DOCS.items():
        if tool == "Read":
            hit = os.path.basename(str(inp.get("file_path") or "").replace("\\", "/")).lower() == name
        elif tool in ("Grep", "Glob"):
            hit = any(name in str(inp.get(k) or "").lower() for k in ("path", "pattern", "glob"))
        else:
            hit = name in str(inp.get("command") or "").lower()
        if hit:
            return msg
    return None


def prints_content(words):
    """True when one shell segment (a word list) is a command that prints file content."""
    if not words:
        return False
    first = os.path.basename(words[0].replace("\\", "/")).lower()
    if first.endswith(".exe"):
        first = first[:-4]
    if first == "git":
        rest = [w.lower() for w in words[1:]]
        sub = next((w for w in rest if not w.startswith("-")), "")
        return sub in GIT_CONTENT_CMDS and not any(w in GIT_NO_CONTENT_FLAGS for w in rest)
    return first in CONTENT_READERS


def reads_old_log(tool, inp):
    """True when the call would show the content of the old RUN_LOG.md (applies to the PM as well)."""
    import re

    def base(value):
        return os.path.basename(str(value or "").replace("\\", "/")).lower()
    if tool == "Read":
        return base(inp.get("file_path")) == OLD_LOG
    if tool == "Grep":
        return OLD_LOG in (base(inp.get("path")), base(inp.get("glob")))
    if tool == "Bash":
        for segment in re.split(r"[;&|\n]+", str(inp.get("command") or "")):
            if OLD_LOG in segment.lower() and prints_content(segment.replace("(", " ").split()):
                return True
    return False


def writes_protected(command):
    import re
    text = re.sub(r"/+", "/", command.replace("\\", "/").lower())
    return (any(re.search(p, text) for p in PROTECTED_PATTERNS)
            and any(re.search(p, text) for p in INTERPRETER_PATTERNS))


def guard(event):
    tool = event.get("tool_name")
    inp = event.get("tool_input") or {}
    if tool not in GUARDED_TOOLS:
        return 0
    if reads_old_log(tool, inp):
        return block(MSG_OLDLOG)
    if event.get("agent_id"):
        pm_msg = pm_only_message(tool, inp)
        if pm_msg:
            return block(pm_msg)
    if tool == "Bash" and writes_protected(str(inp.get("command") or "")):
        return block(MSG_PROTECTED)
    return guard_repeat(event)


# ---- dispatch log (F2) ----
def attempt_number(agent_type, description):
    n = 0
    try:
        with open(os.path.join(project_root(), DISPATCH_LOG), encoding="utf-8") as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                if len(c) > 5 and c[1] == "dispatch" and c[3] == clean(agent_type) and c[5] == clean(description):
                    n += 1
    except OSError:
        pass
    return n + 1


def log_dispatch(event):
    inp = event.get("tool_input") or {}
    agent_type, desc = inp.get("subagent_type") or "", inp.get("description") or ""
    attempt = attempt_number(agent_type, desc)
    append_row(DISPATCH_LOG, [now(), "dispatch", "", agent_type, inp.get("model") or "", desc, attempt,
                              "true" if inp.get("run_in_background") else "false", "", "", ""])
    if attempt >= 4:
        say("PreToolUse", MSG_ATTEMPT % attempt)


def agent_done(event):
    inp = event.get("tool_input") or {}
    resp = event.get("tool_response")
    resp = resp if isinstance(resp, dict) else {}
    launched = resp.get("isAsync") or resp.get("status") == "async_launched"
    append_row(DISPATCH_LOG, [now(), "launched" if launched else "done", resp.get("agentId") or "",
                              resp.get("agentType") or inp.get("subagent_type") or "", resp.get("resolvedModel") or "",
                              inp.get("description") or resp.get("description") or "", "",
                              "true" if launched else "false",
                              "" if launched else resp.get("totalTokens", ""),
                              "" if launched else resp.get("totalDurationMs", ""),
                              "" if launched else resp.get("totalToolUseCount", "")])
    return 0


def subagent_stop(event):
    # Tokens and duration stay blank: values derived from agent_transcript_path were measured to differ from the
    # totals the foreground "done" row carries (tokens ~5% lower, duration ~3x lower), so they would mislead.
    append_row(DISPATCH_LOG, [now(), "stopped", event.get("agent_id") or "", event.get("agent_type") or "", "", "", "",
                              "", "", "", ""])
    return 0


def tag(block, name):
    import re
    m = re.search(r"<%s>\s*(.*?)\s*</%s>" % (name, name), block, re.S)
    return m.group(1) if m else ""


def agent_notify(raw):
    """UserPromptSubmit: one dispatch.tsv row per background-agent <task-notification> in the prompt, which is the
    only hook-visible source of tokens and duration for background agents. Prints nothing (stdout would reach the model).
    Event is "done" when <status> is completed, otherwise the status itself (failed, killed, ...) so that it is
    visible in the log and never mistaken for a completion. A "done" row for an agent_id already in the log is skipped."""
    import re
    if b"<task-notification>" not in raw:
        return 0
    prompt = str(json.loads(raw.decode("utf-8")).get("prompt") or "")
    if "<task-notification>" not in prompt:
        return 0
    try:
        with open(os.path.join(project_root(), DISPATCH_LOG), encoding="utf-8") as f:
            log = [l.rstrip("\n").split("\t") + [""] * 11 for l in f]
    except OSError:
        log = []
    done_ids = {c[2] for c in log if c[1] == "done" and c[2]}
    for block in re.findall(r"<task-notification>(.*?)</task-notification>", prompt, re.S):
        try:
            task_id = tag(block, "task-id")
            if not task_id:
                continue
            status = re.sub(r"[^\w-]", "", tag(block, "status").lower()) or "unknown"
            event = "done" if status == "completed" else status
            if event == "done" and task_id in done_ids:
                continue
            m = re.search(r'Agent\s+"(.*)"\s+(?:finished|failed|was stopped|stopped)', tag(block, "summary"), re.S)
            desc = m.group(1) if m else ""
            known = [c for c in log if c[1] in ("launched", "dispatch") and
                     (c[2] == task_id or (desc and c[5] == clean(desc)))]
            by_id = [c for c in known if c[2] == task_id]
            ref = by_id[-1] if by_id else (known[-1] if known else None)
            usage = tag(block, "usage")
            nums = [tag(usage, n) if re.fullmatch(r"\d+", tag(usage, n)) else "" for n in ("subagent_tokens", "duration_ms", "tool_uses")]
            append_row(DISPATCH_LOG, [now(), event, task_id, ref[3] if ref else "", ref[4] if ref else "",
                                      desc or (ref[5] if ref else ""), "", ref[7] if ref and ref[7] else "true"] + nums)
            if event == "done":
                done_ids.add(task_id)
        except Exception:
            continue
    return 0


# Plugins the harness ships (plugins/), installed apart from the project files with
# "claude plugin install <name>@borry-claude-harness". (name, what is missing without it)
PLUGINS = (
    ("open-items", "진행 상태를 넘길 곳이 없습니다"),
    ("doc-gate", "지시 문서 수정 승인 창이 없습니다"),
)
PLUGIN_MARKETPLACE = "borry-claude-harness"


def read_json_object(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def plugin_warnings():
    """One line per harness plugin that is not installed or is switched off for the user.

    Installation is recorded in <config dir>/plugins/installed_plugins.json ("plugins": {"name@marketplace": [records]})
    and switched off by "name@marketplace": false in <config dir>/settings.json "enabledPlugins". The config dir is
    CLAUDE_CONFIG_DIR, else ~/.claude. Nothing is printed when the install records cannot be read: an unknown
    state is not a warning. Any record counts as installed whatever its scope, so a project-scope install is not
    reported as missing."""
    config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    installed = (read_json_object(os.path.join(config, "plugins", "installed_plugins.json")) or {}).get("plugins")
    if not isinstance(installed, dict):
        return []
    enabled = (read_json_object(os.path.join(config, "settings.json")) or {}).get("enabledPlugins")
    enabled = enabled if isinstance(enabled, dict) else {}
    lines = []
    for name, missing in PLUGINS:
        key = "%s@%s" % (name, PLUGIN_MARKETPLACE)
        if installed.get(key) and enabled.get(key) is not False:
            continue
        lines.append("하네스 경고: %s 플러그인이 설치되지 않았습니다 — %s(claude plugin install %s)" % (name, missing, key))
    return lines


def selfcheck():
    """Print one line per problem; print nothing when the hooks are in place and the plugins are installed."""
    sys.stdout.reconfigure(encoding="utf-8")
    root = project_root()
    try:
        with open(os.path.join(root, ".claude", "settings.json"), encoding="utf-8") as f:
            hooks = json.load(f).get("hooks", {})
    except (OSError, ValueError) as error:
        print("하네스 훅 경고: .claude/settings.json을 읽지 못했습니다 (%s). md 가드가 꺼져 있습니다." % error)
        hooks = None
    for event, mode, label in (("PreToolUse", "md-guard", "md 가드"), ("PreToolUse", "dispatch-check", "구현 지시서 검사"),
                               ("PreToolUse", "guard", "INCIDENTS·옛 RUN_LOG·지시 문서 보호와 반복 실패 차단"),
                               ("PostToolUseFailure", "tool-failure", "반복 실패 알림"),
                               ("PostToolUse", "agent-done", "에이전트 완료 기록"),
                               ("SubagentStop", "agent-stop", "에이전트 종료 기록"),
                               ("UserPromptSubmit", "agent-notify", "백그라운드 에이전트 비용 기록"),
                               ("Stop", "stop-check", "결정 요청 누락 점검")) if hooks is not None else ():
        commands = [h.get("command", "") for group in hooks.get(event, []) for h in group.get("hooks", [])]
        if not any("harness-hook.py" in c and c.rstrip().endswith(mode) for c in commands):
            print("하네스 훅 경고: .claude/settings.json의 %s에 %s 훅이 없습니다. %s 기능이 꺼져 있습니다 — 하네스의 settings.json과 병합하세요." % (event, mode, label))
    try:
        for line in plugin_warnings():
            print(line)
    except Exception:  # an unreadable record is not a problem to report
        pass
    return 0


# ---- stop-check (Stop): a decision request in the final reply that was not recorded ----
STOP_LOG = "logs/stop-check.tsv"  # columns: time, session id (8), decision, milliseconds
STOP_STATE_KEY = "stop_check"  # in the per-session state file: {"question", "turn"} after a block
STOP_JUDGE_ENV = "HARNESS_STOP_JUDGE"  # set to 1 in the judge's own claude process: no recursion
STOP_JUDGE_CMD_ENV = "HARNESS_STOP_JUDGE_CMD"  # JSON list replacing the claude command (tests); same stdin, stdout like claude's JSON
STOP_JUDGE_TIMEOUT = 20  # seconds; the judge failing or being late never blocks
STOP_JUDGE_TIMEOUT_ENV = "HARNESS_STOP_JUDGE_TIMEOUT"  # seconds, tests only
STOP_JUDGE_MODEL = "haiku"
STOP_TAIL = 1500  # characters of the reply the judge sees
# Measured with this text: 1 false positive in 54 negatives, no certain positive missed.
STOP_JUDGE_SYSTEM = ('You judge one message that an AI assistant wrote to a user (usually Korean). '
'Decide whether the assistant is, at the end of this message, stopped and waiting for the user: it has put to the user a question, a request for approval/confirmation, or a choice among options, and needs the answer before it can continue that item. The request can be anywhere in the message (for example a "decision needed" section followed by status notes).\n'
'needs_decision = true only for such a request the assistant is waiting on now.\n'
'needs_decision = false for: informational reports and explanations; rhetorical questions; the assistant continuing or proceeding anyway; passive availability or invitations to object ("tell me if you disagree", "말씀 주세요", "let me know when you decide", "이의 있으면 말씀해 주세요"); optional offers ("원하시면 …", "if you want I can …"); notes asking the user to check, run or test something later; questions the assistant says it will ask in a future step.\n'
'Reply with JSON only, no prose: {"needs_decision": true|false, "question": "<the pending question in at most 20 words, or empty>"}')
MSG_STOP = '방금 답에 사용자 결정 요청이 있는데 결정 대기에 올리지 않았습니다: "%s". open_items의 ask로 올린 뒤 끝내세요. 결정 요청이 아니면 그대로 끝내세요.'
MSG_STOP_LATE = '[결정 대기 누락] 지난 답의 결정 요청이 결정 대기에 올라가지 않았습니다: "%s". open_items의 ask로 올리세요.'


def user_text(entry):
    """Text of a user entry's message (a string, or its text blocks); '' when it holds only tool results."""
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def starts_turn(entry):
    """A real user prompt: a user entry with text that is not a hook-injected message."""
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isSidechain"):
        return False
    text = user_text(entry).strip()
    return bool(text) and not text.startswith("Stop hook feedback")


def parse_entries(path, last_turn_only=False):
    """Transcript entries in file order. With last_turn_only, reads from the end and stops at the last turn start."""
    with open(path, "rb") as f:
        lines = f.read().split(b"\n")
    entries = []
    for line in (reversed(lines) if last_turn_only else lines):
        try:
            entry = json.loads(line.decode("utf-8"))
        except ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        entries.append(entry)
        if last_turn_only and starts_turn(entry):
            break
    if last_turn_only:
        entries.reverse()
    return entries


def tool_uses(entry):
    content = (entry.get("message") or {}).get("content")
    if entry.get("type") != "assistant" or entry.get("isSidechain") or not isinstance(content, list):
        return []
    return [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]


def records_decision(entries):
    """True when the main session calls AskUserQuestion, or a tool whose name ends with open_items with a non-empty ask."""
    for entry in entries:
        for b in tool_uses(entry):
            name, inp = str(b.get("name") or ""), b.get("input")
            if name == "AskUserQuestion":
                return True
            if name.endswith("open_items") and isinstance(inp, dict) and str(inp.get("ask") or "").strip():
                return True
    return False


def turn_key(entry):
    return entry.get("uuid") or entry.get("timestamp") or ""


def plugin_available(path):
    """True when the transcript shows the open-items tool in this session: an attachment lists the plugin among the MCP
    instructions or a deferred tool name ending with open_items, or a tool_use of one exists. Blind spots: a transcript
    without those entries (other Claude Code versions, a resumed or forked file that lacks them) reads as 'not available',
    so the check passes quietly; a plugin removed mid-session still reads as available."""
    with open(path, "rb") as f:
        lines = [l for l in f.read().split(b"\n") if b"open-items" in l or b"open_items" in l]
    for line in lines:
        try:
            entry = json.loads(line.decode("utf-8"))
        except ValueError:
            continue
        att = entry.get("attachment")
        if isinstance(att, dict):
            names = [n for k, v in att.items() if k.endswith("Names") and isinstance(v, list) for n in v]
            if any(str(n) == "open-items" or str(n).endswith("open_items") for n in names):
                return True
        if any(str(b.get("name") or "").endswith("open_items") for b in tool_uses(entry)):
            return True
    return False


def run_judge(reply):
    """(needs_decision, question) from the small model, or None on any failure (timeout, bad output, missing command)."""
    prompt = "<assistant_message>\n%s\n</assistant_message>" % reply[-STOP_TAIL:]
    custom = os.environ.get(STOP_JUDGE_CMD_ENV)
    if custom:
        cmd = json.loads(custom)
    else:
        exe = shutil.which("claude")
        if not exe:
            return None
        cmd = [exe, "-p", "--model", STOP_JUDGE_MODEL, "--output-format", "json", "--tools", "", "--system-prompt", STOP_JUDGE_SYSTEM,
               "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence"]
    work = tempfile.mkdtemp(prefix="stopjudge-")  # empty folder: no project files and no CLAUDE.md for the judge
    try:
        p = subprocess.run(cmd, input=prompt.encode("utf-8"), capture_output=True, cwd=work, timeout=float(os.environ.get(STOP_JUDGE_TIMEOUT_ENV) or STOP_JUDGE_TIMEOUT),
                           env=dict(os.environ, **{STOP_JUDGE_ENV: "1"}))
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if p.returncode != 0:
        return None
    text = p.stdout.decode("utf-8", "replace")
    try:
        outer = json.loads(text)
        if isinstance(outer, dict) and isinstance(outer.get("result"), str):
            text = outer["result"]
    except ValueError:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        verdict = json.loads(m.group(0))
    except ValueError:
        return None
    needs = verdict.get("needs_decision") if isinstance(verdict, dict) else None
    if not isinstance(needs, bool):
        return None
    return needs, clean(verdict.get("question"), 150)


def stop_decide(event):
    """(outcome, question, turn). Outcomes: skipped-active, skipped-no-reply, skipped-recorded, skipped-no-plugin,
    judge-failed, judged-no, judged-yes."""
    if event.get("stop_hook_active"):
        return "skipped-active", "", ""
    path, reply = event.get("transcript_path"), str(event.get("last_assistant_message") or "")
    if not path or not reply.strip():
        return "skipped-no-reply", "", ""
    entries = parse_entries(path, last_turn_only=True)
    if records_decision(entries):
        return "skipped-recorded", "", ""
    if not plugin_available(path):
        return "skipped-no-plugin", "", ""
    verdict = run_judge(reply)
    if verdict is None:
        return "judge-failed", "", ""
    if not verdict[0]:
        return "judged-no", "", ""
    return "judged-yes", verdict[1], next((turn_key(e) for e in entries if starts_turn(e)), "")


def stop_check(event):
    if os.environ.get(STOP_JUDGE_ENV):
        return 0
    started = time.time()
    try:
        outcome, question, turn = stop_decide(event)
    except Exception:
        outcome, question, turn = "error", "", ""
    try:
        append_row(STOP_LOG, [now(), str(event.get("session_id") or "")[:8], outcome, int((time.time() - started) * 1000)])
    except Exception:
        pass
    if outcome != "judged-yes":
        return 0
    try:
        path = state_path(event)
        state = load_state(path)
        state[STOP_STATE_KEY] = {"question": question, "turn": turn}
        save_state(path, state)
    except Exception:
        pass
    return block(MSG_STOP % question)


def stop_followup(raw):
    """UserPromptSubmit: after a stop-check block, one line for the model when the turn that was sent back still recorded
    nothing; silent when it did. The pending note is cleared either way."""
    event = json.loads(raw.decode("utf-8"))
    path = state_path(event)
    if not os.path.exists(path):
        return
    state = load_state(path)
    slot = state.pop(STOP_STATE_KEY, None)
    if not isinstance(slot, dict):
        return
    save_state(path, state)
    entries = parse_entries(event.get("transcript_path"))
    for i, entry in enumerate(entries):
        if slot.get("turn") and starts_turn(entry) and turn_key(entry) == slot["turn"]:
            end = next((j for j in range(i + 1, len(entries)) if starts_turn(entries[j])), len(entries))
            if not records_decision(entries[i:end]):
                say("UserPromptSubmit", MSG_STOP_LATE % slot.get("question", ""))
            return


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "selfcheck":
        return selfcheck()
    try:
        if mode == "stop-check":  # fails open and silent: nothing on stderr unless it blocks
            try:
                return stop_check(read_event())
            except Exception:
                return 0
        if mode == "agent-notify":  # runs on every user prompt: the task-notification substring test comes before any parsing
            raw = sys.stdin.buffer.read()
            try:
                stop_followup(raw)
            except Exception:
                pass
            return agent_notify(raw)
        event = read_event()
        if mode == "md-guard":
            return md_guard(event)
        if mode == "dispatch-check":
            code = dispatch_check(event)
            if code == 0:
                log_dispatch(event)
            return code
        if mode == "guard":
            return guard(event)
        if mode == "tool-failure":
            return tool_failure(event)
        if mode == "agent-done":
            return agent_done(event)
        if mode == "agent-stop":
            return subagent_stop(event)
    except Exception as error:  # a hook failure must never block the tool call
        sys.stderr.write("harness-hook %s: %r\n" % (mode, error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
