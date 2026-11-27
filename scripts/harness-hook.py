#!/usr/bin/env python3
"""Claude Code hooks for the harness. Wired up in .claude/settings.json.

  python scripts/harness-hook.py md-guard   (PreToolUse, matcher Edit|Write)
  python scripts/harness-hook.py dispatch-check  (PreToolUse, matcher Agent)
  python scripts/harness-hook.py selfcheck  (SessionStart)
  python scripts/harness-hook.py guard      (PreToolUse, matcher Read|Grep|Glob|Bash)
  python scripts/harness-hook.py tool-failure  (PostToolUseFailure, matcher Read|Grep|Glob|Bash)
  python scripts/harness-hook.py agent-done (PostToolUse, matcher Agent)
  python scripts/harness-hook.py agent-notify (UserPromptSubmit)
  python scripts/harness-hook.py block-report [--days N]  (by hand: summary of logs/guard-blocks.tsv and logs/tool-failures.tsv)

md-guard stops the creation of a new markdown file outside the known places and asks for a
decision (edit an existing document, register a new one, or skip). It never blocks edits to
a file that already exists. Line endings are not handled by a hook: .gitattributes (* text=auto) unifies them
inside the repository. dispatch-check reads the prompt of an
Agent call that starts with the implementation-dispatch marker and stops the call when one of
the eight blocks of the dispatch-implementer skill is missing. selfcheck prints a warning into the session
when the hooks above are not wired up, and puts an unread HANDOFF.md note (body and a read date stamped today) into the session context; the shell command that calls it prints its own warning
when python itself is missing, since in that case none of these hooks can run.

guard is one spawn for three checks: a subagent reading INCIDENTS.md or anyone reading the old RUN_LOG.md, an interpreter or a shell command writing an instruction
document, and a third identical attempt after two failures (state in a per-session file in the temp dir). A Bash command is split
into commands respecting quotes and heredocs, and each command is judged by what it does with the file (a count, a copy, a commit
message or a grep pattern does not show it). The shell judgment does not resolve functions, case, eval or variables set by another
command, and it cannot stop a bypass that redirects output to a file and then reads that file. A script file that is written and then run is not seen either, and the PowerShell tool is not wired to guard. Every block adds a row to logs/guard-blocks.tsv (rule id, role, command head).
dispatch-check also appends to logs/dispatch.tsv; agent-done adds the completion rows;
agent-notify adds tokens and duration of finished background agents from their task-notification.

Exit code 2 blocks the tool call and sends stderr to the model. Any internal error exits 0:
a broken hook must not stop work.
"""
import datetime
import fnmatch
import json
import os
import posixpath
import re
import sys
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
    "INCIDENTS.md": "사고 기록 — 사고, 원인, 해결",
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
# Instruction documents no script or shell command may write (matched case-insensitively, either slash, in a Bash command).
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
MSG_OLDLOG = "RUN_LOG.md는 2026-11-21 이전의 실행 기록이라 읽지 않습니다 — 사고는 INCIDENTS.md, 결정은 기획 문서(하네스 자체는 커밋 메시지)를 보세요\n옛 항목이 꼭 필요하면 사용자에게 그 부분을 요청하세요"
MSG_PMDOC = "이 문서는 PM용이라 하위 에이전트는 읽지 않습니다 — 호출한 쪽의 지시와 자기 정의 파일을 따르세요\n꼭 필요한 내용이 있으면 보고에 적어 PM에게 요청하세요"
# Documents a subagent may not read (lowercase name -> block message); the PM may. The old log is listed too
# (a subagent is blocked by the broad name match); the PM is blocked from it by reads_old_log below.
# Value: (rule id in logs/guard-blocks.tsv, message).
PM_ONLY_DOCS = {"incidents.md": ("incidents", MSG_RUNLOG), "run_log.md": ("old-log", MSG_OLDLOG),
                "handoff.md": ("pm-doc", MSG_PMDOC), "orchestration.md": ("pm-doc", MSG_PMDOC)}
# The old log is closed to everyone: lowercase name, and the commands that print file content.
OLD_LOG = "run_log.md"
CONTENT_READERS = {"cat", "head", "tail", "less", "more", "type", "sed", "awk", "grep", "egrep", "fgrep", "rg", "findstr",
                   "get-content", "gc", "select-string", "tac", "nl", "python", "python3", "py", "node"}
# git subcommands that print content, unless one of these flags limits the output to names or counts.
GIT_CONTENT_CMDS = {"diff", "show", "blame", "log"}
GIT_NO_CONTENT_FLAGS = {"--stat", "--numstat", "--shortstat", "--name-only", "--name-status", "--check", "--summary", "-s", "--oneline"}
MSG_PROTECTED = "지시 문서는 셸이나 스크립트로 고칠 수 없습니다 — Edit·Write 도구로 고치세요(사용자 승인 창이 뜹니다)"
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


def append_row(rel_path, cells, header=None):
    path = os.path.join(project_root(), rel_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "ab") as f:
        text = "\t".join(clean(c) for c in cells) + "\n"
        if header and os.fstat(f.fileno()).st_size == 0:
            text = "\t".join(header) + "\n" + text
        f.write(text.encode("utf-8"))


def say(event_name, text):
    """Non-blocking message to the model: documented hookSpecificOutput.additionalContext on stdout, exit 0."""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}}, ensure_ascii=False) + "\n")


def block(text):
    sys.stderr.reconfigure(encoding="utf-8")
    sys.stderr.write(text + "\n")
    return 2


# guard-blocks.tsv columns (header row): time, session (8), role (pm|sub), agent type, tool, rule, command or path (160).
BLOCK_LOG = "logs/guard-blocks.tsv"
BLOCK_HEADER = ["time", "session", "role", "agent_type", "tool", "rule", "detail"]


def log_block(event, rule):
    """One row per guard block; never raises, never writes file contents."""
    try:
        tool, inp = event.get("tool_name"), event.get("tool_input") or {}
        if tool == "Bash":
            detail = inp.get("command")
        elif tool == "Read":
            detail = inp.get("file_path")
        else:
            detail = " ".join(str(inp[k]) for k in ("path", "glob", "pattern") if inp.get(k))
        append_row(BLOCK_LOG, [now(), str(event.get("session_id") or "")[:8], "sub" if event.get("agent_id") else "pm",
                               event.get("agent_type") or "", tool, rule, clean(detail, 160)], BLOCK_HEADER)
    except Exception:
        pass


def block_logged(event, rule, text):
    log_block(event, rule)
    return block(text)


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
        return block_logged(event, "repeat", repeat_message(event))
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


# ---- Bash command analysis: split respecting quotes and heredocs, judge each segment by what it does with a file ----
class Seg:
    """One simple command. words: (text, quoted, is_output_redirect_target); bodies: heredoc bodies fed to it."""
    __slots__ = ("words", "bodies", "ins")  # ins: the word tuples that are the target of an input redirect (`< file`)

    def __init__(self):
        self.words = []
        self.bodies = []
        self.ins = []


class Parser:
    """Flat list of segments of a shell command. Separators (; & | newline, parentheses, backticks, $( ) inside quotes
    do not split; a command substitution inside double quotes is parsed as commands of its own; a heredoc body is
    kept apart from the words. Not a full shell: it only has to be right about where a command and its operands are."""

    def __init__(self, text, segs):
        self.s, self.i, self.segs, self.pending, self.seg = text, 0, segs, [], Seg()

    def flush(self):
        if self.seg.words:
            self.segs.append(self.seg)
        self.seg = Seg()

    def run(self, stop=None):
        s, n = self.s, len(self.s)
        outer, self.seg = self.seg, Seg()
        buf, st, depth = [], {"has": False, "q": False, "out": False, "here": None, "in": False}, 0

        def end_word():
            if st["has"]:
                text = "".join(buf)
                if st["here"] is not None:
                    self.pending.append((text, st["here"], st["q"], self.seg))
                    st["here"] = None
                elif not (text.isdigit() and not st["q"] and st["out"] == "dup"):
                    self.seg.words.append((text, st["q"], st["out"]))
                    if st["in"]:
                        self.seg.ins.append(self.seg.words[-1])
                        st["in"] = False
                    st["out"] = False
            buf.clear()
            st["has"] = st["q"] = False

        def boundary():
            end_word()
            self.flush()

        while self.i < n:
            c = s[self.i]
            nxt = s[self.i + 1:self.i + 2]
            if c == "\\":
                if nxt == "\n":
                    self.i += 2
                    continue
                if nxt and nxt in " \t\"'\\;&|<>()$`*?[]{}#!~":
                    buf.append(nxt)
                    st["has"] = True
                    self.i += 2
                    continue
                buf.append(c)  # a Windows path separator
                st["has"] = True
                self.i += 1
            elif c == "'":
                j = s.find("'", self.i + 1)
                j = n if j < 0 else j
                buf.append(s[self.i + 1:j])
                st["has"] = st["q"] = True
                self.i = j + 1
            elif c == '"':
                st["has"] = st["q"] = True
                self.i += 1
                while self.i < n and s[self.i] != '"':
                    ch = s[self.i]
                    if ch == "\\" and s[self.i + 1:self.i + 2] in ('"', "\\", "$", "`", "\n"):
                        if s[self.i + 1] != "\n":
                            buf.append(s[self.i + 1])
                        self.i += 2
                    elif ch == "$" and s[self.i + 1:self.i + 2] == "(":
                        self.i += 2
                        self.run(")")
                    elif ch == "`":
                        self.i += 1
                        self.run("`")
                    else:
                        buf.append(ch)
                        self.i += 1
                self.i += 1
            elif c in " \t\r":
                end_word()
                self.i += 1
            elif c == "\n":
                boundary()
                self.i += 1
                self.read_heredocs()
            elif c == "#" and not st["has"]:
                j = s.find("\n", self.i)
                self.i = n if j < 0 else j
            elif c in ";|":
                boundary()
                self.i += 1
            elif c == "&":
                if nxt == ">":  # &> file
                    end_word()
                    self.i += 2 + (s[self.i + 2:self.i + 3] == ">")
                    st["out"] = True
                else:
                    boundary()
                    self.i += 1
            elif c == ">":
                fd_err = st["has"] and "".join(buf) == "2" and not st["q"]
                if st["has"] and "".join(buf).isdigit() and not st["q"]:
                    buf.clear()
                    st["has"] = False
                end_word()
                self.i += 1
                while s[self.i:self.i + 1] in (">", "|"):
                    self.i += 1
                if s[self.i:self.i + 1] == "&":
                    self.i += 1
                    st["out"] = "dup"
                else:
                    st["out"] = "err" if fd_err else True
            elif c == "<":
                end_word()
                if s.startswith("<<<", self.i):
                    self.i += 3
                    st["in"] = True
                elif s.startswith("<<", self.i):
                    self.i += 2
                    st["here"] = s[self.i:self.i + 1] == "-"
                    self.i += st["here"]
                else:
                    self.i += 1
                    st["in"] = True
            elif c == "(" or (c == "$" and nxt == "("):
                boundary()
                self.i += 1 if c == "(" else 2
                depth += 1
            elif c == ")":
                boundary()
                self.i += 1
                if stop == ")" and depth == 0:
                    break
                depth = max(0, depth - 1)
            elif c == "`":
                boundary()
                self.i += 1
                if stop == "`":
                    break
            elif c == "$" and nxt == "{":
                j = s.find("}", self.i)
                j = n - 1 if j < 0 else j
                buf.append(s[self.i:j + 1])
                st["has"] = True
                self.i = j + 1
            else:
                buf.append(c)
                st["has"] = True
                self.i += 1
        boundary()
        self.seg = outer

    def read_heredocs(self):
        s, n = self.s, len(self.s)
        pending, self.pending = self.pending, []
        for delim, strip, quoted, seg in pending:
            lines = []
            while self.i < n:
                j = s.find("\n", self.i)
                line = s[self.i:n if j < 0 else j]
                self.i = n if j < 0 else j + 1
                check = line.rstrip("\r")
                if strip:
                    check = check.lstrip("\t")
                if check == delim:
                    break
                lines.append(line)
            body = "\n".join(lines)
            seg.bodies.append(body)
            if not quoted:  # an unquoted heredoc runs $( ) and `` in its body
                for sub in re.findall(r"\$\(([^()]*)\)|`([^`]*)`", body):
                    Parser("".join(sub), self.segs).run()


def parse_bash(command):
    segs = []
    Parser(command, segs).run()
    return segs


# Commands that run anything or print anything only through their own flags; a file operand does not reveal content.
PASS_CMDS = {"wc", "ls", "dir", "ll", "tree", "test", "[", "[[", "stat", "cmp", "file", "du", "df", "md5sum", "sha1sum",
             "sha256sum", "cksum", "basename", "dirname", "realpath", "readlink", "touch", "mkdir", "rm", "rmdir", "chmod",
             "echo", "printf", "true", "false", ":", "cd", "pushd", "popd", "pwd", "export", "set", "unset", "sleep",
             "date", "which", "cp", "mv", "ln", "claude", "for", "in", "case", "esac", "select", "read", "wait"}
SKIP_WORDS = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "!", "{", "}"}
# wrapper -> options that take a value in the next word
WRAPPERS = {"env": {"-u", "-C", "-S"}, "sudo": {"-u", "-g"}, "nohup": set(), "time": set(), "command": set(), "exec": set(),
            "builtin": set(), "nice": {"-n"}, "timeout": {"-k", "-s"}, "stdbuf": set(), "setsid": set(),
            "xargs": {"-n", "-P", "-d", "-L", "-s", "-E", "-I", "-a"}}
SHELLS = {"sh", "bash", "zsh", "dash"}
READER_INTERPRETERS = {"python", "python3", "py", "node"}
OTHER_INTERPRETERS = {"perl", "ruby", "powershell", "pwsh", "deno", "bun", "php", "lua"}
INLINE_FLAGS = {"-c", "-e", "-command", "-encodedcommand"}
# The harness's own tools: python scripts/<tool> with an instruction document as an argument is not an unknown script.
HARNESS_TOOLS = ("lint-harness.py", "incidents.py", "split-doc.py", "harness-hook.py", "checkpoint-commit.sh", "test-*.py")
STDOUT_OPERANDS = {"-", "/dev/stdout", "/dev/stderr", "/dev/tty", "/dev/fd/1", "/dev/fd/2"}
# Options of the pattern readers that take a value (the pattern itself comes from -e / the first positional).
VALUE_LETTERS = {"e", "f", "m", "A", "B", "C", "d", "D", "g", "t", "T", "j", "M"}
PATTERN_READERS = {"grep", "egrep", "fgrep", "rg", "ag", "ack", "awk", "gawk", "sed", "findstr", "select-string"}
COUNT_ONLY_LETTERS = {"c", "l", "L", "q"}
TEMP_MARKERS = ("/tmp/", "appdata/local/temp", ".scratch/", "mktemp", "$temp", "${temp}", "$tmp", "${tmp}", "$tmpdir",
                "${tmpdir}", "%temp%", "%tmp%", "$env:temp", "/var/folders/")


def cmd_name(word):
    name = os.path.basename(word.replace("\\", "/")).lower()
    return name[:-4] if name.endswith(".exe") else name


def is_interpreter(cmd):
    return cmd in READER_INTERPRETERS or cmd in OTHER_INTERPRETERS or re.fullmatch(r"python[\d.]+", cmd) is not None


def lead(words):
    """Words of a segment from the real command on: assignments, shell keywords and wrappers (env, timeout, xargs...) dropped."""
    i = 0
    while i < len(words):
        text = words[i][0]
        low = text.lower()
        if re.match(r"[A-Za-z_]\w*=", text):
            i += 1
        elif low in SKIP_WORDS:
            i += 1
        elif cmd_name(text) in WRAPPERS:
            valued = WRAPPERS[cmd_name(text)]
            i += 1
            while i < len(words) and words[i][0].startswith("-"):
                i += 2 if words[i][0] in valued else 1
            if low == "timeout" and i < len(words):
                i += 1
        else:
            break
    return words[i:]


def names_path(text, name):
    """True when the word refers to the file `name` (last path component, maybe after a git ref or an option's =)."""
    t = text.replace("\\", "/").lower()
    return re.search(r"(?:^|[/:=,])" + re.escape(name) + r"(?:\.[a-z0-9]{1,5}|~|:\d[\d:,-]*)?$", t) is not None


def harness_tool(args):
    """True when the interpreter's script is one of the harness's own tools (scripts/<tool>)."""
    ts = [a[0] for a in args if not a[2]]
    i = 0
    while i < len(ts) and ts[i].startswith("-") and ts[i] != "-":
        i += 2 if ts[i] in ("-X", "-W") else 1
    if i >= len(ts):
        return False
    path = ts[i].replace("\\", "/")
    return (os.path.basename(os.path.dirname(path)) == "scripts"
            and any(fnmatch.fnmatch(os.path.basename(path), pat) for pat in HARNESS_TOOLS))


def inline_interpreter(cmd, args, seg):
    ts = [a[0].lower() for a in args]
    if cmd in SHELLS:
        return any(re.fullmatch(r"-\w*c\w*", t) for t in ts) or bool(seg.bodies)
    if is_interpreter(cmd):
        return any(t in INLINE_FLAGS for t in ts) or "-" in ts or bool(seg.bodies)
    return False


def pattern_reader_operands(cmd, args):
    """(file operands, True when the flags only count/list/edit in place). The pattern or program is not an operand."""
    operands, given, skip, take, quiet = [], False, False, False, False
    for text, _, out in args:
        if out:
            continue
        if skip or take:
            if take:
                operands.append(text)  # a glob or a patterns/program file: it names files, so it counts
            skip = take = False
            continue
        if cmd == "findstr" and re.fullmatch(r"/[A-Za-z](:.*)?", text):
            continue
        if text.startswith("--"):
            key, eq, value = text.partition("=")
            if key in ("--regexp", "--expression"):
                given = True
                skip = not eq
            elif key in ("--count", "--files-with-matches", "--files-without-match", "--quiet", "--silent") and cmd != "sed":
                quiet = True
            elif key == "--in-place":
                quiet = True
            elif key in ("--file", "--glob", "--iglob", "--include"):
                given = given or key == "--file"
                if eq:
                    operands.append(value)
                else:
                    take = True
            elif eq:
                operands.append(value)
        elif text.startswith("-") and len(text) > 1:
            letters = text[1:]
            for k, letter in enumerate(letters):
                if cmd == "sed" and letter == "i":
                    quiet = True
                if cmd in ("grep", "egrep", "fgrep", "rg", "ag", "ack") and letter in COUNT_ONLY_LETTERS and not (cmd == "rg" and letter == "L"):
                    quiet = True
                if letter in VALUE_LETTERS and not (cmd in ("sed", "awk", "gawk") and letter not in ("e", "f")):
                    if letter == "e":
                        given = True
                        skip = k == len(letters) - 1
                    elif letter in ("f", "g"):
                        given = given or letter == "f"
                        take = k == len(letters) - 1
                    elif k == len(letters) - 1:
                        skip = True
                    break
        elif not given:
            given = True  # the first positional is the pattern or the program
        else:
            operands.append(text)
    return operands, quiet


GIT_CONTENT_CMDS_ALL = GIT_CONTENT_CMDS | {"cat-file", "grep"}
GIT_NO_CONTENT_FLAGS_ALL = GIT_NO_CONTENT_FLAGS | {"-c", "-l", "-q", "--count", "--files-with-matches"}


def git_reveals(args, name):
    ts = [a[0] for a in args if not a[2]]
    i = 0
    while i < len(ts) and ts[i].startswith("-"):
        i += 2 if ts[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    sub = ts[i].lower() if i < len(ts) else ""
    rest = ts[i + 1:]
    if sub not in GIT_CONTENT_CMDS_ALL or any(t.lower() in GIT_NO_CONTENT_FLAGS_ALL for t in rest):
        return False
    return any(names_path(t, name) for t in rest)


def assignments(command):
    """{variable: value} for literal NAME=value assignments and `for NAME in LIST` loops of the command (quotes removed)."""
    found = {}
    for var, value in re.findall(r"(?:^|[\s;&|(])(?:export\s+)?([A-Za-z_]\w*)=(\"[^\"]*\"|'[^']*'|[^\s;&|]*)", command):
        found[var] = value[1:-1] if value[:1] in "\"'" and len(value) > 1 else value
    for var, items in re.findall(r"\bfor\s+(\w+)\s+in\s+([^;\n]*?)\s*(?:;|\n)\s*do\b", command):
        found[var] = (found[var] + " " if var in found else "") + items
    return found


def expanded(seg, env):
    """The segment with $VAR / ${VAR...} replaced by the value assigned in the same command (split into words)."""
    if not env or not any("$" in w[0] for w in seg.words):
        return seg
    new = Seg()
    new.bodies = seg.bodies
    for word in seg.words:
        text, quoted, out = word
        replaced = re.sub(r"\$(\w+)|\$\{(\w+)[^}]*\}", lambda m: env.get(m.group(1) or m.group(2), m.group(0)), text)
        whole = out or re.match(r"[A-Za-z_]\w*=", text)  # a redirect target or an assignment stays one word
        pieces = replaced.split() if replaced != text and not whole else [replaced]
        for piece in pieces:
            new.words.append((piece, quoted, out))
            if any(word is x for x in seg.ins):
                new.ins.append(new.words[-1])
    return new


def seg_reveals(seg, name, strict, env=None):
    """True when this command would show the content of the file `name`, or cannot be judged and mentions it.
    strict: the name in an unknown command's arguments counts (subagents and PM-only documents); otherwise only
    commands known to print content count (the old RUN_LOG.md)."""
    words = lead(expanded(seg, env).words)
    if not words:
        return False
    cmd, args = cmd_name(words[0][0]), words[1:]
    operands = [a[0] for a in args if not a[2]]
    hidden = any(a[2] is True and a[0] not in STDOUT_OPERANDS for a in args)  # `> file`: the output does not come back
    if cmd == "git":
        return not hidden and git_reveals(args, name)
    if os.path.basename(os.path.dirname(words[0][0].replace("\\", "/"))) == "scripts" and any(
            fnmatch.fnmatch(cmd, pat) for pat in HARNESS_TOOLS):
        return False  # scripts/lint-harness.py run directly
    if cmd in ("cp", "mv", "ln"):
        return any(names_path(o, name) for o in operands) and any(o in STDOUT_OPERANDS for o in operands)
    if cmd in PASS_CMDS:
        return False
    if cmd == "diff" and any(o in ("-q", "--brief") for o in operands):
        return False
    if cmd == "find":
        return any(o in ("-exec", "-execdir", "-ok") for o in operands) and any(name in o.lower() for o in operands)
    if cmd in SHELLS:
        for k, o in enumerate(operands):
            if re.fullmatch(r"-\w*c\w*", o) and k + 1 < len(operands):
                return bash_reveals(operands[k + 1], name, strict, env)
        if seg.bodies:
            return any(bash_reveals(b, name, strict, env) for b in seg.bodies)
        if harness_tool(args):
            return False
    elif is_interpreter(cmd):
        if harness_tool(args):
            return False
        # A heredoc script cannot be judged; the old RUN_LOG.md rule never looked inside one (the PM appends with them).
        mentioned = any(name in t.lower() for t in operands + (seg.bodies if strict else []))
        return mentioned and (strict or cmd in READER_INTERPRETERS)
    elif cmd in PATTERN_READERS:
        files, quiet = pattern_reader_operands(cmd, args)
        return not quiet and not hidden and any(names_path(f, name) for f in files)
    elif cmd in CONTENT_READERS:
        return not hidden and any(names_path(o, name) for o in operands if o != "-")
    return strict and any(name in o.lower() for o in operands)


def bash_reveals(command, name, strict, env=None):
    env = dict(env or {}, **assignments(command))
    return any(seg_reveals(seg, name, strict, env) for seg in parse_bash(command))


def base_lower(value):
    return os.path.basename(str(value or "").replace("\\", "/")).lower()


def pm_only_hit(tool, inp, name):
    if tool == "Read":
        return base_lower(inp.get("file_path")) == name
    if tool == "Grep":  # the search pattern may name a document; only where it searches counts
        return any(name in str(inp.get(k) or "").lower() for k in ("path", "glob"))
    if tool == "Glob":
        return any(name in str(inp.get(k) or "").lower() for k in ("path", "pattern"))
    return bash_reveals(str(inp.get("command") or ""), name, True)


def pm_only_rule(tool, inp):
    """(rule id, message) for the first PM-only document the call names, else None."""
    for name, (rule, msg) in PM_ONLY_DOCS.items():
        if pm_only_hit(tool, inp, name):
            return rule, msg
    return None


def reads_old_log(tool, inp):
    """True when the call would show the content of the old RUN_LOG.md (applies to the PM as well)."""
    if tool == "Read":
        return base_lower(inp.get("file_path")) == OLD_LOG
    if tool == "Grep":
        return OLD_LOG in (base_lower(inp.get("path")), base_lower(inp.get("glob")))
    if tool == "Bash":
        return bash_reveals(str(inp.get("command") or ""), OLD_LOG, False)
    return False


def temp_vars(command):
    """Names of shell variables assigned a temp path or a mktemp result somewhere in the command."""
    found = {}
    for var, value in re.findall(r"(?:^|[\s;&|(])(?:export\s+)?([A-Za-z_]\w*)=(\"[^\"]*\"|'[^']*'|\$\([^()]*\)[^\s;&|]*|[^\s;&|]*)", command):
        found[var] = value.lower()
    names = set()
    for _ in range(3):
        for var, value in found.items():
            if any(m in value for m in TEMP_MARKERS) or any("$" + v in value or "${" + v + "}" in value for v in names):
                names.add(var)
    return names


def points_to_temp(token, tvars, cwd_temp):
    """True when a path in a command clearly lies in a temp or scratch folder."""
    t = token.replace("\\", "/").lower()
    if any(m in t for m in TEMP_MARKERS):
        return True
    if any(re.search(r"\$\{?" + re.escape(v.lower()) + r"\b\}?", t) for v in tvars):
        return True
    return cwd_temp and not re.match(r"[/~$%]|[a-z]:", t) and ".." not in t


def names_protected(text, tvars, cwd_temp):
    """True when the text names an instruction document that is not clearly a fixture in a temp folder."""
    t = re.sub(r"/+", "/", text.replace("\\", "/").lower())
    for pattern in PROTECTED_PATTERNS:
        for m in re.finditer(pattern, t):
            a, b = m.start(), m.end()
            while a > 0 and t[a - 1] not in " \t\r\n\"'()<>|;&=,":
                a -= 1
            while b < len(t) and t[b] not in " \t\r\n\"'()<>|;&=,":
                b += 1
            if not points_to_temp(t[a:b], tvars, cwd_temp):
                return True
    return False


PROTECTED_TARGET = (r"(?:^|/)(?:claude|handoff|orchestration|coding_guide)\.md$",
                    r"(?:^|/)\.claude/settings\.json$",
                    r"(?:^|/)\.claude/(?:agents|skills)(?:/|$)")


def protected_target(text, tvars, cwd_temp):
    """True when a word that is written to is exactly an instruction document (CLAUDE.md.bak is not) or lies under
    .claude/agents|skills, and is not clearly a fixture in a temp folder. `..` is folded first: `.scratch/../CLAUDE.md` is no fixture."""
    t = text.replace("\\", "/").lower()
    if t.startswith("of="):  # dd
        t = t[3:]
    t = posixpath.normpath(re.sub(r"/+", "/", t)) if t else t
    return any(re.search(p, t) for p in PROTECTED_TARGET) and not points_to_temp(t, tvars, cwd_temp)


def git_write_operands(args):
    """Files `git checkout -- <file>` / `git restore <file>` put an old content into (`restore --staged` only unstages)."""
    ts = [a[0] for a in args if not a[2]]
    i = 0
    while i < len(ts) and ts[i].startswith("-"):
        i += 2 if ts[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    sub, rest = (ts[i].lower(), ts[i + 1:]) if i < len(ts) else ("", [])
    if sub not in ("checkout", "restore"):
        return []
    if sub == "restore" and any(t in ("--staged", "-S") for t in rest) and not any(t in ("--worktree", "-W") for t in rest):
        return []
    return [t for t in rest if not (t.startswith("-") and len(t) > 1)]


def shell_write_targets(cmd, args, seg):
    """Words this command writes to: redirect targets, tee/truncate operands, the files of sed -i / perl -i / ruby -i,
    the destination of cp/mv/install/ln (and the source of mv), dd of=, the files git checkout/restore overwrite."""
    args = [a for a in args if not any(a is x for x in seg.ins)]  # `< file` is read, not written
    ops = [a[0] for a in args if not a[2]]
    plain = [o for o in ops if not (o.startswith("-") and len(o) > 1)]
    targets = [w[0] for w in seg.words if w[2] and w[0] not in STDOUT_OPERANDS and w[0] != "/dev/null"]
    if cmd in ("tee", "truncate"):
        targets += plain
    elif cmd == "sed":
        files, in_place = pattern_reader_operands(cmd, args)
        targets += files if in_place else []
    elif cmd in ("perl", "ruby") and any(re.fullmatch(r"-[a-z]*i\S*", o) for o in ops):
        targets += plain
    elif cmd in ("cp", "mv", "install", "ln") and len(plain) >= 2:
        dest = next((ops[k + 1] for k, o in enumerate(ops[:-1]) if o in ("-t", "--target-directory")), None)
        dest = dest or next((o.split("=", 1)[1] for o in ops if o.startswith("--target-directory=")), plain[-1])
        targets.append(dest)
        if cmd == "mv":
            targets += [p for p in plain if p != dest]  # moving a document away rewrites its place
    elif cmd == "dd":
        targets += [o for o in ops if o.lower().startswith("of=")]
    elif cmd == "git":
        targets += git_write_operands(args)
    return targets


def writes_protected(command):
    """An inline interpreter (-c/-e, heredoc, sh -c) in a command that names an instruction document, except where
    the document is only a message/operand of a command that cannot rewrite it or lies in a temp folder; or a shell
    command whose write target (redirect, tee, sed -i, cp/mv destination...) is an instruction document."""
    tvars, cwd_temp, interp, named, env = temp_vars(command), False, False, False, assignments(command)
    for seg in parse_bash(command):
        xseg = expanded(seg, env)
        xwords = lead(xseg.words)
        if any(protected_target(t, tvars, cwd_temp)
               for t in shell_write_targets(cmd_name(xwords[0][0]) if xwords else "", xwords[1:], xseg)):
            return True
        words = lead(seg.words)
        if not words:
            continue
        cmd, args = cmd_name(words[0][0]), words[1:]
        operands = [a[0] for a in args if not a[2]]
        if cmd in ("cd", "pushd"):
            target = next((o for o in operands if not o.startswith("-")), "")
            cwd_temp = points_to_temp(target, tvars, False) if target and target != ".." else cwd_temp
            continue
        outs = [a[0] for a in args if a[2]]
        if is_interpreter(cmd) and harness_tool(args):
            texts = outs  # the harness's own tool: a document as its argument is not a script writing it
        elif inline_interpreter(cmd, args, seg):
            interp = True
            texts = [a[0] for a in args] + seg.bodies
        elif (cmd in PASS_CMDS or cmd == "git"
              or (cmd in CONTENT_READERS and not is_interpreter(cmd) and not (cmd == "sed" and any(re.match(r"-[a-z]*i", o) for o in operands)))):
            texts = outs  # copies, commits, messages and readers cannot rewrite the document themselves
        else:
            texts = [a[0] for a in args]
        if any(names_protected(t, tvars, cwd_temp) for t in texts):
            named = True
    return interp and named


def runs_handoff_script(command):
    """True when the command runs scripts/handoff.py (directly or as the script of an interpreter, also inside sh -c).
    Reading the file or running its test is not running it."""
    for seg in parse_bash(command):
        words = lead(seg.words)
        if not words:
            continue
        cmd, args = cmd_name(words[0][0]), words[1:]
        operands = [a[0] for a in args if not a[2]]
        if cmd == "handoff.py":
            return True
        if cmd in SHELLS:
            for k, o in enumerate(operands):
                if re.fullmatch(r"-\w*c\w*", o) and k + 1 < len(operands) and runs_handoff_script(operands[k + 1]):
                    return True
            if any(runs_handoff_script(b) for b in seg.bodies):
                return True
        elif is_interpreter(cmd):
            i = 0
            while i < len(operands) and operands[i].startswith("-") and operands[i] != "-":
                if operands[i].lower() in INLINE_FLAGS:
                    break
                i += 2 if operands[i] in ("-X", "-W") else 1
            if i < len(operands) and not operands[i].startswith("-") and base_lower(operands[i]) == "handoff.py":
                return True
    return False


def guard(event):
    tool = event.get("tool_name")
    inp = event.get("tool_input") or {}
    if tool not in GUARDED_TOOLS:
        return 0
    if reads_old_log(tool, inp):
        return block_logged(event, "old-log", MSG_OLDLOG)
    if event.get("agent_id"):
        hit = pm_only_rule(tool, inp)
        if hit:
            return block_logged(event, hit[0], hit[1])
    if event.get("agent_id") and tool == "Bash" and runs_handoff_script(str(inp.get("command") or "")):
        return block_logged(event, "pm-doc", MSG_PMDOC)
    if tool == "Bash" and writes_protected(str(inp.get("command") or "")):
        return block_logged(event, "protected-write", MSG_PROTECTED)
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


def block_report(days):
    import collections
    blocks, fails = read_tsv(BLOCK_LOG, days), read_tsv(FAILURE_LOG, days)
    sys.stdout.reconfigure(encoding="utf-8")
    if not blocks and not fails:
        print("기록 없음 (%s, %s)" % (BLOCK_LOG, FAILURE_LOG))
        return 0
    span = "최근 %d일" % days if days else "전체"
    print("하네스 차단 보고 (%s) - 차단 %d건, 반복 실패 %d건" % (span, len(blocks), len(fails)))
    rows = [r + [""] * 7 for r in blocks]  # time, session, role, agent_type, tool, rule, detail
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
    frows = [r + [""] * 6 for r in fails]  # time, caller, agent_type, tool, input, error
    if frows:
        print("[반복 실패 - 도구별]")
        print("\n".join(top_lines(collections.Counter(r[3] for r in frows), 6)))
        print("[반복 실패 - 자주 반복된 명령 머리 상위 8]")
        print("\n".join(top_lines(collections.Counter(norm_head(failure_command(r[4])) for r in frows), 8)))
        print("[반복 실패 - 첫 오류 줄 상위 5]")
        print("\n".join(top_lines(collections.Counter(re.sub(r"\d+", "N", r[5])[:80] for r in frows), 5)))
    return 0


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


# Plugins the harness ships (plugins/). (name, what is missing without it, how the installer turns it on, required)
# open-items is enabled per project by the installer.
PLUGINS = (
    ("open-items", "진행 상태를 넘길 곳이 없습니다", "claude plugin install open-items@borry-claude-harness --scope local", True),
)
NOT_ON = "--plugin-dir로 시작했다면 설정에 흔적이 없으니 무시하세요"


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
        if required:
            lines.append("하네스 경고: %s 플러그인이 이 프로젝트 설정에서 켜져 있지 않습니다 — %s. 프로젝트 루트에서: %s (%s)"
                         % (name, missing, command, NOT_ON))
        else:
            lines.append("하네스 안내: %s 플러그인(선택)은 이 프로젝트 설정에서 켜져 있지 않습니다 — %s(%s)" % (name, missing, NOT_ON))
    return lines


HANDOFF_FILE = "HANDOFF.md"
HANDOFF_MAX_LINES = 24
HANDOFF_NOTICES = {
    "read": ("하네스 안내: 인수인계 쪽지가 %(read)s에 이미 읽혔습니다(작성 날짜 %(written)s) — 그 뒤 인수인계 없이 세션이 끝났습니다. "
             "python scripts/handoff.py read 로 읽고 현재 진행과 비교해 사용자에게 알리세요. 맞지 않으면 사용자에게 물은 뒤 편집 도구로 본문을 비웁니다."),
    "unstamped": ("하네스 안내: HANDOFF.md에 본문이 있는데 작성 날짜가 없습니다 — 사용자에게 알리세요. "
                  "방금 쓴 쪽지라면 python scripts/handoff.py written --session <목록 id> 를 실행합니다."),
    "old-format": "하네스 안내: HANDOFF.md가 옛 형식입니다(작성 날짜·읽은 날짜·쓴 세션 줄이 없음). 새 양식으로 바꾸는 방법은 README의 설치 절에 있습니다.",
}
def load_handoff():
    """scripts/handoff.py next to this file, loaded by path (the state rules live there only). Raises when it cannot be loaded."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("harness_handoff", os.path.join(os.path.dirname(os.path.abspath(__file__)), "handoff.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def handoff_note(root):
    return load_handoff().parse(os.path.join(root, HANDOFF_FILE))


def stdin_event():
    """The SessionStart payload from stdin; {} when stdin is empty, not UTF-8, not JSON or not an object. Never raises."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return {}
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        return event if isinstance(event, dict) else {}
    except Exception:
        return {}


def today_string():
    """HARNESS_TODAY (YYYY-MM-DD) when set and valid (tests inject the date), else the local date."""
    value = os.environ.get("HARNESS_TODAY", "")
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            datetime.date.fromisoformat(value)
            return value
    except ValueError:
        pass
    return datetime.date.today().isoformat()


def handoff_notices(root, start_event):
    """Lines for the note: for an unread note the body between two announcement lines, with the read date stamped now (skipped when the
    writing session itself resumes or continues after compaction); one state line for read, unstamped and old-format; then a length line
    when the file is over the advised size."""
    module = load_handoff()
    path = os.path.join(root, HANDOFF_FILE)
    note = module.parse(path)
    lines = []
    if note.state == "unread":
        same = str(start_event.get("session_id") or "")[:8].lower() == note.session.lower()
        if not (same and start_event.get("source") in ("resume", "compact")):
            today = today_string()
            try:
                reason = "" if module.write_cells(path, note, [None, today, None]) else "개행·범위 검증 실패, 원본을 복구했습니다"
            except Exception as error:
                reason = type(error).__name__
            stamped = "읽은 날짜를 %s로 찍었습니다." % today if not reason else "읽은 날짜를 찍지 못했습니다(%s)." % reason
            lines.append("하네스 안내: 인수인계 쪽지입니다(작성 날짜 %s, 쓴 세션 %s). %s 쓴 세션의 목록을 open_items의 adopt로 이어받아 "
                         "시작점과 조심할 것을 계획에 올리세요." % (note.written, note.session, stamped))
            lines.append(note.body)
            lines.append("하네스 안내: 인수인계 쪽지 끝.")
    elif note.state in HANDOFF_NOTICES:
        lines.append(HANDOFF_NOTICES[note.state] % {"written": note.written, "read": note.read, "session": note.session})
    if note.line_count > HANDOFF_MAX_LINES:
        lines.append("하네스 안내: %s가 %d줄입니다(권장 %d줄 안쪽). 다음 인수인계 때 통째로 고쳐 쓰고 지난 내용은 지우세요."
                     % (HANDOFF_FILE, note.line_count, HANDOFF_MAX_LINES))
    return lines


def selfcheck():
    """Print one line per problem; print nothing when the hooks are in place and the plugins are installed."""
    sys.stdout.reconfigure(encoding="utf-8")
    start_event = stdin_event()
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
                               ("UserPromptSubmit", "agent-notify", "백그라운드 에이전트 비용 기록")) if hooks is not None else ():
        commands = [h.get("command", "") for group in hooks.get(event, []) for h in group.get("hooks", [])]
        if not any("harness-hook.py" in c and c.rstrip().endswith(mode) for c in commands):
            print("하네스 훅 경고: .claude/settings.json의 %s에 %s 훅이 없습니다. %s 기능이 꺼져 있습니다 — 하네스의 settings.json과 병합하세요." % (event, mode, label))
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
    return 0


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "selfcheck":
        return selfcheck()
    if mode == "block-report":  # a command for the PM, not a hook: no stdin
        days = None
        if "--days" in sys.argv[2:]:
            try:
                days = float(sys.argv[sys.argv.index("--days") + 1])
            except (IndexError, ValueError):
                sys.stdout.reconfigure(encoding="utf-8")
                print("사용법: harness-hook.py block-report [--days N]")
                return 0
        return block_report(days)
    try:
        if mode == "agent-notify":  # runs on every user prompt: the task-notification substring test comes before any parsing
            return agent_notify(sys.stdin.buffer.read())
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
    except Exception as error:  # a hook failure must never block the tool call
        sys.stderr.write("harness-hook %s: %r\n" % (mode, error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
