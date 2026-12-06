"""Shell command analysis: split a command line into commands and judge what each does with a file."""
import fnmatch
import os
import re
from .secret_patterns import SecretNames


CONTENT_READERS = {"cat", "head", "tail", "less", "more", "type", "sed", "awk", "grep", "egrep", "fgrep", "rg", "findstr",
                   "get-content", "gc", "select-string", "tac", "nl", "python", "python3", "py", "node"}


# git subcommands that print content, unless one of these flags limits the output to names or counts.
GIT_CONTENT_CMDS = {"diff", "show", "blame", "log"}


GIT_NO_CONTENT_FLAGS = {"--stat", "--numstat", "--shortstat", "--name-only", "--name-status", "--check", "--summary", "-s", "--oneline"}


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


# The harness's own tools: python scripts/<tool> with an instruction document or a hook code path as an argument is not an unknown script.
HARNESS_TOOLS = ("lint-harness.py", "incidents.py", "split-doc.py", "harness-hook.py", "handoff.py", "checkpoint-commit.sh", "test-*.py")


STDOUT_OPERANDS = {"-", "/dev/stdout", "/dev/stderr", "/dev/tty", "/dev/fd/1", "/dev/fd/2"}


# Options of the pattern readers that take a value (the pattern itself comes from -e / the first positional).
VALUE_LETTERS = {"e", "f", "m", "A", "B", "C", "d", "D", "g", "t", "T", "j", "M"}


PATTERN_READERS = {"grep", "egrep", "fgrep", "rg", "ag", "ack", "awk", "gawk", "sed", "findstr", "select-string"}


COUNT_ONLY_LETTERS = {"c", "l", "L", "q"}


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


def mentions(text, name, inline=False):
    """True when the word (or, inline, the script text) names `name`: a lowercase file name, or the secret-file matcher."""
    if isinstance(name, SecretNames):
        return name.inline(text) if inline else name.operand(text)
    return name in text.lower()


def names_path(text, name):
    """True when the word refers to the file `name` (last path component, maybe after a git ref or an option's =)."""
    if isinstance(name, SecretNames):
        return name.operand(text)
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
    if cmd == "cmd":  # cmd /c "..." and cmd /k "..." (// is the MSYS spelling; /c"..." arrives as one word with the text after the flag)
        return any(re.fullmatch(r"/{1,2}[ck]", t) or re.match(r"/{1,2}[ck]\S*\s", t) for t in ts)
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
        return any(o in ("-exec", "-execdir", "-ok") for o in operands) and any(mentions(o, name) for o in operands)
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
        mentioned = any(mentions(t, name, inline=True) for t in operands + (seg.bodies if strict else []))
        return mentioned and (strict or cmd in READER_INTERPRETERS)
    elif cmd in PATTERN_READERS:
        files, quiet = pattern_reader_operands(cmd, args)
        return not quiet and not hidden and any(names_path(f, name) for f in files)
    elif cmd in CONTENT_READERS:
        return not hidden and any(names_path(o, name) for o in operands if o != "-")
    return strict and any(mentions(o, name) for o in operands)


def bash_reveals(command, name, strict, env=None):
    env = dict(env or {}, **assignments(command))
    return any(seg_reveals(seg, name, strict, env) for seg in parse_bash(command))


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


def delete_operands(cmd, args):
    """Words `rm`, `unlink` and `git rm` delete (options skipped; after `--` everything is an operand). `git rm --cached` only untracks, the
    file stays: no operands, like `git restore --staged` above. Not seen: find -delete, shutil/os calls, cmdlets, a file deleted by a script."""
    ts = [a[0] for a in args if not a[2]]
    if cmd == "git":
        i = 0
        while i < len(ts) and ts[i].startswith("-"):
            i += 2 if ts[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
        if i >= len(ts) or ts[i].lower() != "rm":
            return []
        ts = ts[i + 1:]
    elif cmd not in ("rm", "unlink"):
        return []
    found, options = [], True
    for t in ts:
        if options and t == "--":
            options = False
        elif options and t.startswith("-") and len(t) > 1:
            if cmd == "git" and len(t) >= 4 and "--cached".startswith(t):  # git takes any unambiguous abbreviation
                return []
        else:
            found.append(t)
    return found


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


# ---- PowerShell reading (the PowerShell tool): statements split outside quotes, here-strings, comments and brackets; stages split at | ----
# The commands a PowerShell stage may start with and still only read (cmdlets and their aliases, plus a few native tools). Deliberately
# narrow; git and the harness's own tools are read as well (see ps_step_is_read in docs_rules.py). The one list of reads for the PowerShell tool.
POWERSHELL_READ_CMDS = frozenset(
    "get-content gc cat type select-string sls get-item gi get-childitem gci ls dir test-path get-filehash resolve-path measure-object "
    "findstr rg grep wc compare-object diff select-object where-object sort-object format-table format-list out-host out-string".split())


# The delete cmdlets and aliases: a one-stage statement that starts with one of these and names an instruction document or hook code asks the user
# (rule protected-delete-ask, like rm) instead of blocking. The one list of deletes for the PowerShell tool.
POWERSHELL_DELETE_CMDS = frozenset("remove-item ri rm del erase rd rmdir".split())


PS_HERE_START = re.compile(r"[ \t]*\r?\n")  # what must follow @' or @" for a here-string


class PsStatement:
    """One PowerShell statement: text (as written, comments left out), steps (one list of (word, quoted, False) tuples per pipeline
    stage; the Seg word shape, so harness_tool can read them), complex (a ( { or backtick outside quotes, or a $( inside a double-quoted string)."""
    __slots__ = ("text", "steps", "complex")

    def __init__(self):
        self.text = []
        self.steps = [[]]
        self.complex = False


def parse_powershell(command):
    """Statements of a PowerShell command line. A statement ends at ; newline && || and at an & that is not the call operator, outside quotes,
    here-strings (@'...'@ and @"..."@), comments (# to the end of the line, <# #>) and brackets. '' is a quote inside '...', a backtick
    escapes inside "...". Not a PowerShell parser: it only has to be right about where a statement and its first word are."""
    s, n = command, len(command)
    out, st = [], PsStatement()
    buf, has, quoted, depth, i = [], False, False, 0, 0

    def end_word():
        nonlocal buf, has, quoted
        if has:
            st.steps[-1].append(("".join(buf), quoted, False))
        buf, has, quoted = [], False, False

    def end_statement():
        nonlocal st
        end_word()
        if "".join(st.text).strip() or any(st.steps):
            out.append(st)
        st = PsStatement()

    def keep(text, word=None):  # the text of the statement; word: the unquoted content that goes into the current word
        nonlocal has
        st.text.append(text)
        if word is not None:
            buf.append(word)
            has = True

    while i < n:
        c, two = s[i], s[i:i + 2]
        if c == "'":
            j = i + 1
            while j < n and not (s[j] == "'" and s[j + 1:j + 2] != "'"):
                j += 2 if s[j] == "'" else 1
            keep(s[i:j + 1], s[i + 1:j].replace("''", "'"))
            quoted = True
            i = j + 1
        elif c == '"':
            j = i + 1
            while j < n and not (s[j] == '"' and s[j + 1:j + 2] != '"'):
                if s[j] == "$" and s[j + 1:j + 2] == "(":
                    st.complex = True
                j += 2 if s[j] in "`\"" else 1
            keep(s[i:j + 1], s[i + 1:j])
            quoted = True
            i = j + 1
        elif c == "@" and not has and s[i + 1:i + 2] in ("'", '"') and (here := PS_HERE_START.match(s, i + 2)):
            q, start = s[i + 1], here.end()
            j = s.find("\n" + q + "@", start - 1)
            body, end = (s[start:], n) if j < 0 else (s[start:j], j + 3)
            if q == '"' and "$(" in body:
                st.complex = True
            keep(s[i:end], body)
            quoted = True
            i = end
        elif c == "#" and not has:
            j = s.find("\n", i)
            keep(" ")
            i = n if j < 0 else j
        elif two == "<#" and not has:
            j = s.find("#>", i + 2)
            keep(" ")
            i = n if j < 0 else j + 2
        elif c == "`":
            st.complex = True
            keep(s[i:i + 2], s[i + 1:i + 2])
            i += 2
        elif c in " \t\r":
            end_word()
            keep(c)
            i += 1
        elif c == "\n" and depth == 0:
            keep(c)
            end_statement()
            i += 1
        elif c == "\n":
            end_word()
            keep(c)
            i += 1
        elif c == ";" and depth == 0:
            end_statement()
            i += 1
        elif two in ("&&", "||") and depth == 0:
            end_statement()
            i += 2
        elif c == "|" and depth == 0:
            end_word()
            keep(c)
            st.steps.append([])
            i += 1
        elif c == "&" and depth == 0 and s[i - 1:i] != ">":  # not 2>&1
            if has or st.steps[-1]:  # a command is running in this stage: `a & b` ends the statement
                end_statement()
            else:  # the call operator: it stays a word, and the command word is the next one
                keep(c)
                st.steps[-1].append(("&", False, False))
            i += 1
        else:
            if c in "({":
                depth += 1
                st.complex = True
            elif c in ")}":
                depth = max(0, depth - 1)
            keep(c, c)
            i += 1
    end_statement()
    return out
