"""Rules about instruction documents, HANDOFF.md, the old RUN_LOG.md and INCIDENTS.md."""
import os
import posixpath
import re
from .common import SHELL_TOOLS
from .shell import CONTENT_READERS, INLINE_FLAGS, PASS_CMDS, POWERSHELL_DELETE_CMDS, POWERSHELL_READ_CMDS, SHELLS, assignments, bash_reveals, cmd_name, delete_operands, expanded, harness_tool, inline_interpreter, is_interpreter, lead, parse_bash, parse_powershell, shell_write_targets


# The instruction documents and the hook code (scripts/harness-hook.py, scripts/harness_hook/) no script or shell command may write: the one place the set is written (lowercase; matched
# case-insensitively, either slash). It mirrors the Edit(...) rules in .claude/settings.json permissions.ask; scripts/lint-harness.py checks
# that every entry has such a rule, reading this literal with ast.literal_eval (never importing it), so keep it a pure literal. Both matchers below derive from it.
PROTECTED_DOCS = {
    "named": ("claude.md", "handoff.md", "md-allowlist.txt"),  # by file name, wherever they sit (md-allowlist.txt registers new document kinds)
    "claude_files": ("settings.json", "hook-messages.md"),  # files directly in a .claude/ folder
    "claude_dirs": ("agents", "skills"),  # everything under .claude/<dir>/
    "hook_code": ("scripts/harness-hook.py", "scripts/harness_hook/"),  # 저장소 기준 경로; /로 끝나면 그 폴더 아래 전부
}


def protected_alt(key):
    return "|".join(re.escape(n) for n in PROTECTED_DOCS[key])


# For a name inside a command text (an inline interpreter script, a message...). The hook code (its own file and folder, one pattern per entry)
# is named by the path from the repository root, with the same look-behind as a document name.
PROTECTED_PATTERNS = (
    r"(?<![\w.-])(?:%s)\b" % protected_alt("named"),
    r"\.claude/(?:%s)/" % protected_alt("claude_dirs"),
    r"\.claude/(?:%s)\b" % protected_alt("claude_files"),
) + tuple(r"(?<![\w.-])" + re.escape(e) + ("" if e.endswith("/") else r"\b") for e in PROTECTED_DOCS["hook_code"])


# Documents a subagent may not read (lowercase name -> rule id in logs/guard-blocks.tsv, which is also the message name); the PM may.
# The old log is listed too (a subagent is blocked by the broad name match); the PM is blocked from it by reads_old_log below.
HANDOFF_DOC = "handoff.md"


PM_ONLY_DOCS = {"incidents.md": "incidents", "run_log.md": "old-log", "handoff.md": "pm-doc"}


# The old log is closed to everyone: lowercase name, and the commands that print file content.
OLD_LOG = "run_log.md"


# INCIDENTS.md is closed to the PM too (it uses scripts/incidents.py); judged like the old log, but only for the PM.
INCIDENTS_DOC = "incidents.md"


TEMP_MARKERS = ("/tmp/", "appdata/local/temp", ".scratch/", "mktemp", "$temp", "${temp}", "$tmp", "${tmp}", "$tmpdir",
                "${tmpdir}", "%temp%", "%tmp%", "$env:temp", "/var/folders/")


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


def reveals_handoff(tool, inp):
    """True when the call would show the content of HANDOFF.md. Strict judgment (an unknown command that names the file counts): the
    consequence is one approval click, not a block. Glob lists names only."""
    return tool != "Glob" and pm_only_hit(tool, inp, HANDOFF_DOC)


def pm_only_rule(tool, inp):
    """Rule id for the first PM-only document the call names, else None."""
    for name, rule in PM_ONLY_DOCS.items():
        if pm_only_hit(tool, inp, name):
            return rule
    return None


def reveals_closed_doc(tool, inp, name):
    """True when the call would show the content of the document `name` (lowercase), judged only by commands known to print content."""
    if tool == "Read":
        return base_lower(inp.get("file_path")) == name
    if tool == "Grep":
        return name in (base_lower(inp.get("path")), base_lower(inp.get("glob")))
    if tool in SHELL_TOOLS:
        return bash_reveals(str(inp.get("command") or ""), name, False)
    return False


def reads_old_log(tool, inp):
    """True when the call would show the content of the old RUN_LOG.md (applies to the PM as well)."""
    return reveals_closed_doc(tool, inp, OLD_LOG)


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


def protected_word(text, tvars, cwd_temp):
    """The first word of the text, as written, that names an instruction document and is not clearly a fixture in a temp folder; else None."""
    chars, pos = [], []  # the text folded (lowercase, one kind of slash, no doubled slash), and where each folded character came from
    for k, ch in enumerate(text):
        for c in ch.replace("\\", "/").lower():
            if not (c == "/" and chars and chars[-1] == "/"):
                chars.append(c)
                pos.append(k)
    t = "".join(chars)
    for pattern in PROTECTED_PATTERNS:
        for m in re.finditer(pattern, t):
            a, b = m.start(), m.end()
            while a > 0 and t[a - 1] not in " \t\r\n\"'()<>|;&=,":
                a -= 1
            while b < len(t) and t[b] not in " \t\r\n\"'()<>|;&=,":
                b += 1
            if not points_to_temp(t[a:b], tvars, cwd_temp):
                return text[pos[a]:pos[b - 1] + 1]
    return None


def names_protected(text, tvars, cwd_temp):
    """True when the text names an instruction document that is not clearly a fixture in a temp folder."""
    return protected_word(text, tvars, cwd_temp) is not None


# For a word that is written to: exactly the document (CLAUDE.md.bak is not), or a path under a protected .claude/ folder.
PROTECTED_TARGET = (r"(?:^|/)(?:%s)$" % protected_alt("named"),
                    r"(?:^|/)\.claude/(?:%s)$" % protected_alt("claude_files"),
                    r"(?:^|/)\.claude/(?:%s)(?:/|$)" % protected_alt("claude_dirs")
                    ) + tuple(r"(?:^|/)" + re.escape(e.rstrip("/")) + ("(?:/|$)" if e.endswith("/") else "$") for e in PROTECTED_DOCS["hook_code"])


def protected_target(text, tvars, cwd_temp):
    """True when a word that is written to is exactly an instruction document (CLAUDE.md.bak is not) or lies under
    .claude/agents|skills, and is not clearly a fixture in a temp folder. `..` is folded first: `.scratch/../CLAUDE.md` is no fixture."""
    t = text.replace("\\", "/").lower()
    if t.startswith("of="):  # dd
        t = t[3:]
    t = posixpath.normpath(re.sub(r"/+", "/", t)) if t else t
    return any(re.search(p, t) for p in PROTECTED_TARGET) and not points_to_temp(t, tvars, cwd_temp)


def deletes_protected(command):
    """The first operand (as written) of an rm / unlink / git rm that is an instruction document by the same matching as a write target
    (so `.claude/skills` and `.claude/agents` and what lies under them count as they fall out of it). Folders are not judged otherwise:
    `rm -rf .claude` and `rm -rf .` pass."""
    tvars, cwd_temp, env = temp_vars(command), False, assignments(command)
    for seg in parse_bash(command):
        words = lead(expanded(seg, env).words)
        if not words:
            continue
        cmd, args = cmd_name(words[0][0]), words[1:]
        if cmd in ("cd", "pushd"):
            target = next((a[0] for a in args if not a[2] and not a[0].startswith("-")), "")
            cwd_temp = points_to_temp(target, tvars, False) if target and target != ".." else cwd_temp
            continue
        for operand in delete_operands(cmd, args):
            if protected_target(operand, tvars, cwd_temp):
                return operand
    return None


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


def ps_command_word(words):
    """The command of a PowerShell stage: its first word, lowercase, without .exe, a leading & call operator skipped; "" when there is none."""
    k = 0
    while k < len(words) and words[k][0] == "&" and not words[k][1]:
        k += 1
    if k >= len(words):
        return ""
    low = words[k][0].lower()
    return low[:-4] if low.endswith(".exe") else low


def ps_step_is_read(words):
    """True when a PowerShell stage only reads: a command of the read list, git (its writing subcommands have rules of their own), or a harness tool."""
    word = ps_command_word(words)
    if word in POWERSHELL_READ_CMDS or word == "git":
        return True
    k = next((k for k, w in enumerate(words) if w[0] != "&" or w[1]), len(words))
    return k < len(words) and is_interpreter(cmd_name(words[k][0])) and harness_tool(words[k + 1:])


def powershell_verdict(command):
    """How the PowerShell tool judges a command, on top of the rules every shell command meets: None (passes), ("block", None), or ("ask", word)
    for the word that names the document a plain delete would remove. A statement that names no instruction document passes. One that does passes
    only as a read (every stage reads, no ( { or backtick), asks as a plain one-stage delete, and is blocked otherwise; a block in any statement
    wins over an ask. A name inside a comment is not a name; a name only mentioned (a message, CLAUDE.md.bak) counts, like the inline interpreters."""
    tvars, asked = temp_vars(command), None
    for st in parse_powershell(command):
        word = protected_word("".join(st.text), tvars, False)
        if not word or (not st.complex and all(ps_step_is_read(w) for w in st.steps)):
            continue
        if not st.complex and len(st.steps) == 1 and ps_command_word(st.steps[0]) in POWERSHELL_DELETE_CMDS:
            asked = asked or ("ask", word)
        else:
            return ("block", None)
    return asked


def handoff_invocations(command):
    """The operands after scripts/handoff.py, one list per call in the command (directly or as the script of an interpreter, also inside
    sh -c). Reading the file or running its test is not running it."""
    for seg in parse_bash(command):
        words = lead(seg.words)
        if not words:
            continue
        cmd, args = cmd_name(words[0][0]), words[1:]
        operands = [a[0] for a in args if not a[2]]
        if cmd == "handoff.py":
            yield operands
        if cmd in SHELLS:
            for k, o in enumerate(operands):
                if re.fullmatch(r"-\w*c\w*", o) and k + 1 < len(operands):
                    yield from handoff_invocations(operands[k + 1])
            for b in seg.bodies:
                yield from handoff_invocations(b)
        elif is_interpreter(cmd):
            i = 0
            while i < len(operands) and operands[i].startswith("-") and operands[i] != "-":
                if operands[i].lower() in INLINE_FLAGS:
                    break
                i += 2 if operands[i] in ("-X", "-W") else 1
            if i < len(operands) and not operands[i].startswith("-") and base_lower(operands[i]) == "handoff.py":
                yield operands[i + 1:]


def runs_handoff_script(command):
    """True when the command runs scripts/handoff.py."""
    return any(True for _ in handoff_invocations(command))


def runs_handoff_clear(command):
    """True when the command runs scripts/handoff.py with the subcommand clear (the one that empties the note)."""
    return any(o.lower() == "clear" for rest in handoff_invocations(command) for o in rest)


def runs_incidents_write(command):
    """True when the command runs scripts/incidents.py with add, again or close (directly or as the script of an interpreter, also
    inside sh -c). list is read-only and passes; so does reading the script or running its test."""
    for seg in parse_bash(command):
        words = lead(seg.words)
        if not words:
            continue
        cmd, args = cmd_name(words[0][0]), words[1:]
        operands = [a[0] for a in args if not a[2]]
        rest = None
        if cmd == "incidents.py":
            rest = operands
        elif cmd in SHELLS:
            for k, o in enumerate(operands):
                if re.fullmatch(r"-\w*c\w*", o) and k + 1 < len(operands) and runs_incidents_write(operands[k + 1]):
                    return True
            if any(runs_incidents_write(b) for b in seg.bodies):
                return True
        elif is_interpreter(cmd):
            i = 0
            while i < len(operands) and operands[i].startswith("-") and operands[i] != "-":
                if operands[i].lower() in INLINE_FLAGS:
                    break
                i += 2 if operands[i] in ("-X", "-W") else 1
            if i < len(operands) and not operands[i].startswith("-") and base_lower(operands[i]) == "incidents.py":
                rest = operands[i + 1:]
        if rest is not None:
            sub = rest[0].lower() if rest else ""
            if sub not in ("list", "-h", "--help"):  # no subcommand is the usage message, but an unknown future one is treated as a write
                return True
    return False
