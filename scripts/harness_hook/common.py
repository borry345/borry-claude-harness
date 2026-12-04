"""Messages, block/ask/say output, logs and per-session state. Part of the harness_hook folder."""
import hashlib
import json
import os
import sys
import time
from .secret_patterns import redact


# The hook texts: .claude/hook-messages.md in the project (a section "## name"; its "> " line is a note for people and is dropped).
MESSAGES = ".claude/hook-messages.md"


def parse_messages(text):
    """{name: text} from the message file: "## name" starts a section, a first "> " line is dropped, blank lines around the body go,
    inner lines (and a line's own leading spaces) stay as written. The first section of a name wins."""
    sections, name, lines = {}, None, []

    def close():
        if name is not None and name not in sections:
            body = list(lines)
            while body and not body[0].strip():
                body.pop(0)
            if body and (body[0].startswith("> ") or body[0] == ">"):
                body.pop(0)
            while body and not body[0].strip():
                body.pop(0)
            while body and not body[-1].strip():
                body.pop()
            sections[name] = "\n".join(body)

    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith("## "):
            close()
            name, lines = line[3:].strip(), []
        else:
            lines.append(line)
    close()
    return sections


def message(key, notice=False, **blanks):
    """The text called `key` in the message file, filled with `blanks` (str.format) when any are given. A missing file, name or empty
    text, or a fill that fails, gives a short default text instead: the caller's verdict never depends on this file."""
    try:
        with open(os.path.join(project_root(), MESSAGES), encoding="utf-8-sig") as f:
            text = parse_messages(f.read()).get(key)
        if not text:
            raise KeyError(key)
        return text.format(**blanks) if blanks else text
    except Exception:
        return '%s(문구 파일 %s에서 "%s"을 찾지 못했습니다).' % ("하네스 안내" if notice else "하네스 훅이 막았습니다", MESSAGES, key)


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


# ---- logs, per-session state, guard (F1-F3) ----
FAILURE_LOG = "logs/tool-failures.tsv"


# tool-failures.tsv columns: time, caller, agent_type, tool, input, error_first_line
GUARDED_TOOLS = ("Read", "Grep", "Glob", "Bash", "PowerShell")


SHELL_TOOLS = ("Bash", "PowerShell")  # tools whose input.command is a shell command line


def repeat_message(event, notice=False):
    return message("repeat-sub", notice=notice) if event.get("agent_id") else message("repeat-main", notice=notice)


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


def ask(text):
    """PreToolUse permissionDecision "ask": the user sees the reason in the approval window (a run without one denies the call and the model
    gets the reason). stdout JSON with exit 0. The reason stays ASCII-escaped (json.dumps default): a Korean text through a console
    code page can arrive garbled."""
    sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                                        "permissionDecisionReason": text}}) + "\n")
    return 0


def block(text):
    sys.stderr.reconfigure(encoding="utf-8")
    sys.stderr.write(text + "\n")
    return 2


# guard-blocks.tsv columns (header row): time, session (8), role (pm|sub), agent type, tool, rule, command or path (160).
BLOCK_LOG = "logs/guard-blocks.tsv"


BLOCK_HEADER = ["time", "session", "role", "agent_type", "tool", "rule", "detail"]


def log_block(event, rule, detail=None):
    """One row per guard block; never raises, never writes file contents. `detail` replaces the default (the command head or the path)."""
    try:
        tool, inp = event.get("tool_name"), event.get("tool_input") or {}
        if detail is not None:
            pass
        elif tool in SHELL_TOOLS:
            detail = inp.get("command")
        elif tool == "Read":
            detail = inp.get("file_path")
        else:
            detail = " ".join(str(inp[k]) for k in ("path", "glob", "pattern") if inp.get(k))
        append_row(BLOCK_LOG, [now(), str(event.get("session_id") or "")[:8], "sub" if event.get("agent_id") else "pm",
                               event.get("agent_type") or "", tool, rule, clean(redact(detail), 160)], BLOCK_HEADER)
    except Exception:
        pass


def block_logged(event, rule, text, detail=None):
    log_block(event, rule, detail)
    return block(text)


def ask_logged(event, rule, text):
    log_block(event, rule)
    return ask(text)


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
    """The call's identity as a SHA-256 hex digest: the state file never holds the command text."""
    text = "%s|%s" % (event.get("tool_name"), json.dumps(event.get("tool_input"), sort_keys=True, ensure_ascii=False))
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


# Streak rule (per caller): a failure of the same key as the previous failure adds 1, any other failure restarts at 1.
# The streak is cleared at the caller's next guarded call when (a) that call is a different call, or (b) the previous
# guarded call did not fail (its tool_use_id has no failure event, i.e. it succeeded). The guard sees only
# Read|Grep|Glob|Bash|PowerShell, so only those tools take part.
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
