"""Secret file access judgment and the commit/forced-add scan."""
import os
import posixpath
import re
from .common import SHELL_TOOLS, clean, message, project_root, relative
from .secret_patterns import SECRET, SECRET_VALUES, WORD_SPLIT, is_secret_name, value_hits
from .shell import PASS_CMDS, SHELLS, Seg, assignments, cmd_name, expanded, lead, parse_bash, seg_reveals, shell_write_targets


SECRET_GLOB = re.compile(r"\*{0,2}(?:\.env(?:\.\*|\*)?|\.(?:pem|key|p12|pfx)|id_(?:rsa|dsa|ecdsa|ed25519)\*?)")


# Commands that only name, test or delete a file; the cmdlets that write one (PowerShell has no redirect to parse).
SECRET_PASS_CMDS = {"test-path", "get-item", "get-childitem", "gci", "resolve-path", "remove-item", "ri", "split-path", "join-path", "get-location"}


SECRET_WRITE_CMDLETS = {"set-content", "add-content", "out-file", "new-item", "copy-item", "move-item", "clear-content", "tee-object", "sc", "ac", "ni", "cpi", "mi"}


SECRET_LIMIT = 2 * 1024 * 1024  # characters the commit scan reads in total


GIT_TIMEOUT = 15


def secret_token(text):
    """The first word of the text that names a secret file (what the log and the message show), else a placeholder."""
    for tok in re.split(WORD_SPLIT, text):
        if SECRET.operand(tok):
            return clean(tok.replace("\\", "/"), 120)
    return "(경로를 찾지 못함)"


def shown_path(path):
    """A path as the text and the log show it: relative to the project when it lies inside, forward slashes, cut."""
    return clean((relative(path, project_root()) if path else None) or path.replace("\\", "/"), 120)


def secret_glob(glob):
    base = str(glob or "").replace("\\", "/").split("/")[-1].lower()
    return is_secret_name(base) or SECRET_GLOB.fullmatch(base) is not None


def without_redirects(seg):
    """The segment with its output redirects turned into plain words: `cat .env > copy` still hands the content on."""
    new = Seg()
    new.bodies = seg.bodies
    new.words = [(t, q, False if o is True else o) for t, q, o in seg.words]
    new.ins = [new.words[i] for i, w in enumerate(seg.words) if any(w is x for x in seg.ins)]
    return new


def secret_shell(command, env=None):
    """("secret-file-write" | "secret-read", path) when a shell command line writes a secret file or would show or hand on its content."""
    env = dict(env or {}, **assignments(command))
    segs = parse_bash(command)
    for seg in segs:
        x = expanded(seg, env)
        words = lead(x.words)
        cmd, args = (cmd_name(words[0][0]), words[1:]) if words else ("", [])
        targets = shell_write_targets(cmd, args, x)
        operands = [a[0] for a in args if not a[2]]
        if cmd in SECRET_WRITE_CMDLETS:
            targets += [o for o in operands if not o.startswith("-")]
        if cmd in SHELLS:
            inner = [operands[k + 1] for k, o in enumerate(operands[:-1]) if re.fullmatch(r"-\w*c\w*", o)] + list(seg.bodies)
            for text in inner:
                found = secret_shell(text, env)
                if found:
                    return found
        for t in targets:
            if SECRET.operand(t):
                return "secret-file-write", secret_token(t)
    for seg in segs:
        x = without_redirects(expanded(seg, env))
        words = lead(x.words)
        cmd, args = (cmd_name(words[0][0]), words[1:]) if words else ("", [])
        if cmd in SECRET_PASS_CMDS:
            continue
        plain = [a[0] for a in args if not a[2] and not (a[0].startswith("-") and len(a[0]) > 1)]
        hit = seg_reveals(x, SECRET, True, env)
        if not hit and cmd in ("cp", "mv", "install", "ln") and len(plain) >= 2:
            hit = any(SECRET.operand(o) for o in plain[:-1])  # the copy of a secret file is a way to read it
        if not hit and cmd not in PASS_CMDS and any(SECRET.operand(w[0]) for w in x.ins):
            hit = True
        if hit:
            return "secret-read", secret_token(" ".join(w[0] for w in x.words) or command)
    return None


def secret_access(tool, inp):
    """(rule, path) when the call would show a secret file's content, or write one through the shell; else None."""
    if tool == "Read":
        path = str(inp.get("file_path") or "")
        return ("secret-read", shown_path(path)) if SECRET.operand(path) else None
    if tool == "Grep":
        for key, test in (("path", SECRET.operand), ("glob", secret_glob)):
            if test(str(inp.get(key) or "")):
                return "secret-read", shown_path(str(inp[key]))
        return None
    if tool in SHELL_TOOLS:
        return secret_shell(str(inp.get("command") or ""))
    return None


# -- commit scan: what a commit would take in, read from git --
class ScanSkipped(Exception):
    """The scan could not run to the end; the text says why: "size" (over the read limit) or "git" (git failed or timed out)."""


def git_text(cwd, args, budget):
    """(returncode, text) of one git call. Reads at most budget[0] characters (what is left of the scan's allowance) and kills git after
    GIT_TIMEOUT seconds. Raises ScanSkipped when a limit is hit or git cannot start."""
    import subprocess
    import threading
    fired = []
    try:
        proc = subprocess.Popen(["git", "-c", "core.quotepath=false", "-C", cwd] + args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace", env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
    except OSError:
        raise ScanSkipped("git")
    timer = threading.Timer(GIT_TIMEOUT, lambda: (fired.append(1), proc.kill()))
    timer.start()
    try:
        out = proc.stdout.read(budget[0] + 1)
        if len(out) > budget[0]:
            proc.kill()
            raise ScanSkipped("size")
        proc.wait()
    finally:
        timer.cancel()
        proc.stdout.close()
    if fired:
        raise ScanSkipped("git")
    budget[0] -= len(out)
    return proc.returncode, out


def split_git_command(args):
    """(subcommand, rest, folders) of the words after `git`; folders are the -C values in order."""
    ts = [a[0] for a in args if not a[2]]
    i, folders = 0, []
    while i < len(ts) and ts[i].startswith("-"):
        if ts[i] == "-C" and i + 1 < len(ts):
            folders.append(ts[i + 1])
        i += 2 if ts[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    return (ts[i].lower(), ts[i + 1:], folders) if i < len(ts) else ("", [], folders)


COMMIT_LONG_VALUES = {"--message", "--file", "--author", "--date", "--template", "--cleanup", "--reuse-message", "--reedit-message", "--fixup",
                      "--squash", "--trailer", "--pathspec-from-file"}


def commit_reads_tree(rest):
    """True when `git commit` takes in more than the index: -a/--all, -i/-o, --include/--only or a path."""
    i = 0
    while i < len(rest):
        t = rest[i]
        if t == "--":
            return i + 1 < len(rest)
        if t.startswith("--"):
            if t.split("=")[0] in ("--all", "--include", "--only"):
                return True
            if t in COMMIT_LONG_VALUES:
                i += 1
        elif t.startswith("-") and len(t) > 1:
            for k, letter in enumerate(t[1:]):
                if letter in "aio":
                    return True
                if letter in "mFCct":
                    i += k == len(t) - 2
                    break
        else:
            return True
        i += 1
    return False


WHOLE_REPO = None  # a forced-add path entry that stands for every file of the repository


def forced_add_paths(rest):
    """The path words of `git add` when it carries -f/--force (and is not a dry run), else []. WHOLE_REPO stands in for the whole
    repository: -A/--all/--no-ignore-removal with no path, or a pathspec that starts with ':' (:/, :!x)."""
    paths, forced, dry, everything, i, options = [], False, False, False, 0, True
    while i < len(rest):
        t = rest[i]
        if options and t == "--":
            options = False
        elif options and t.startswith("--"):
            forced = forced or t == "--force"
            dry = dry or t == "--dry-run"
            if t in ("--all", "--no-ignore-removal"):
                everything = True
            elif t in ("--ignore-removal", "--no-all"):
                everything = False
            i += t == "--pathspec-from-file"
        elif options and t.startswith("-") and len(t) > 1:
            forced = forced or "f" in t[1:]
            dry = dry or "n" in t[1:]
            everything = everything or "A" in t[1:]
        else:
            paths.append(WHOLE_REPO if t.startswith(":") else t)
        i += 1
    if dry or not forced:
        return []
    return paths or ([WHOLE_REPO] if everything else [])


CD_COMMANDS = {"cd", "chdir", "set-location", "sl", "pushd"}


def commit_plan(command):
    """None when the command neither commits nor force-adds. Else (mode, folders, forced): mode is None when only `git add -f` is there,
    "cached" for a plain commit of the index, "tree" when the commit (or a git add in the same command, or scripts/checkpoint-commit.sh)
    takes in the work tree; folders are the places (relative to the call's folder, "" for it) the commits run in, from -C and cd;
    forced is [(folder, path)] for the paths of git add -f."""
    commits, forced, state = [], [], {"tree": False, "staged": False}

    def walk(text, here):
        for seg in parse_bash(text):
            words = lead(seg.words)
            if not words:
                continue
            cmd, args = cmd_name(words[0][0]), words[1:]
            operands = [a[0] for a in args if not a[2]]
            if cmd in CD_COMMANDS:
                target = [o for o in operands if not o.startswith("-") and o.lower() != "/d"][:1]
                if target and not re.search(r"[$~%`]", target[0]):
                    here = os.path.join(here, target[0])
            elif cmd == "git":
                sub, rest, folders = split_git_command(args)
                where = os.path.join(here, *folders) if folders else here
                if sub == "commit":
                    commits.append(where)
                    state["tree"] = state["tree"] or commit_reads_tree(rest)
                elif sub in ("add", "stage", "rm", "mv", "apply"):
                    state["staged"] = True
                    if sub in ("add", "stage"):
                        forced.extend((where, path) for path in forced_add_paths(rest))
            elif cmd == "checkpoint-commit.sh" or (cmd in SHELLS and any(os.path.basename(o.replace("\\", "/")) == "checkpoint-commit.sh" for o in operands)):
                commits.append(here)
                state["tree"] = True
            if cmd in SHELLS:
                for k, o in enumerate(operands[:-1]):
                    if re.fullmatch(r"-\w*c\w*", o):
                        walk(operands[k + 1], here)
                for b in seg.bodies:
                    walk(b, here)

    walk(command, "")
    if not commits and not forced:
        return None
    mode = None if not commits else "tree" if state["tree"] or state["staged"] else "cached"
    return mode, list(dict.fromkeys(commits)), forced


def scan_added_lines(diff, hits):
    """Adds (path, line, kind) to hits for each key value on a line that a unified diff adds."""
    path, number, header = None, 0, True
    for raw in diff.split("\n"):
        if raw.startswith("diff --git "):
            path, header = None, True
        elif header and raw.startswith("+++ "):
            target = raw[4:].split("\t")[0]
            path = target[2:] if target.startswith("b/") else None
        elif raw.startswith("@@"):
            header = False
            m = re.match(r"@@ -\S+ \+(\d+)", raw)
            number = int(m.group(1)) if m else 0
        elif not header and raw.startswith("+") and path:
            hits.extend((path, number, kind) for kind, pattern in SECRET_VALUES if pattern.search(raw))
            number += 1


def commit_findings(cwd, mode):
    """[(path, line or None, kind)] found in what a commit of this mode takes in; None when cwd is not in a git work tree.
    Raises ScanSkipped when the read limit or the git time limit is hit."""
    budget = [SECRET_LIMIT]

    def git_ok(args):
        code, text = git_text(cwd, args, budget)
        if code != 0:
            raise ScanSkipped("git")
        return text

    if git_text(cwd, ["rev-parse", "--is-inside-work-tree"], budget)[0] != 0:
        return None
    base = ["diff", "--no-color", "--no-ext-diff", "--no-renames", "--diff-filter=d"]
    untracked = []
    if mode == "tree":
        has_head = git_text(cwd, ["rev-parse", "--verify", "-q", "HEAD"], budget)[0] == 0
        base.append("HEAD" if has_head else "4b825dc642cb6eb9a060e54bf8d69288fbee4904")
        untracked = [n for n in git_ok(["ls-files", "--others", "--exclude-standard", "-z"]).split("\0") if n]
    else:
        base.append("--cached")
    paths = [n for n in git_ok(base + ["--name-only", "-z"]).split("\0") if n]
    hits = [(n, None, "secret file name") for n in paths + untracked if is_secret_name(os.path.basename(n))]
    scan_added_lines(git_ok(base + ["-U0"]), hits)
    top = git_ok(["rev-parse", "--show-toplevel"]).strip() or cwd
    for n in untracked:
        full = os.path.join(top, n)
        if not os.path.isfile(full) or os.path.islink(full):
            continue
        try:
            with open(full, "rb") as f:
                raw = f.read(budget[0] + 1)
        except OSError:
            continue
        if len(raw) > budget[0]:
            raise ScanSkipped("size")
        budget[0] -= len(raw)
        if b"\0" not in raw[:8192]:
            hits.extend((n, number, kind) for number, kind in value_hits(raw.decode("utf-8", errors="replace")))
    return hits


COMMIT_ROWS_SHOWN = 30


FORCED_FILES_LIMIT = 20000  # files the scan of a forced folder or wildcard lists


def forced_files(base, path):
    """The files a forced-add path names: the file itself, the files under a folder, the matches of a wildcard (as paths under base)."""
    import glob
    full = os.path.join(base, path)
    found, listed = [], 0
    for top in glob.glob(full, recursive=True) if re.search(r"[*?\[]", path) else [full]:
        if os.path.isdir(top) and not os.path.islink(top):
            for folder, names, files in os.walk(top):
                names[:] = [n for n in names if n != ".git"]
                for n in files:
                    found.append(os.path.join(folder, n))
                    listed += 1
                    if listed > FORCED_FILES_LIMIT:
                        raise ScanSkipped("size")
        elif os.path.isfile(top) and not os.path.islink(top):
            found.append(top)
    return found


def read_hits(full, shown, budget):
    """[(shown, line, kind)] for the key values in one file, read inside the scan's allowance (ScanSkipped when it runs out). A file that
    is missing, a link or binary gives []."""
    if os.path.islink(full) or not os.path.isfile(full):
        return []
    try:
        with open(full, "rb") as f:
            raw = f.read(budget[0] + 1)
    except OSError:
        return []
    if len(raw) > budget[0]:
        raise ScanSkipped("size")
    budget[0] -= len(raw)
    if b"\0" in raw[:8192]:
        return []
    return [(shown, number, kind) for number, kind in value_hits(raw.decode("utf-8", errors="replace"))]


def forced_findings(forced, with_content):
    """[(path, line or None, kind)] for the paths of `git add -f` that are given as base folder and path. A name is judged as typed; with
    with_content the files the path names are read (inside the scan's allowance) for key values and judged by name too."""
    budget, hits = [SECRET_LIMIT], []
    for base, path in forced:
        if path is WHOLE_REPO:
            top = git_text(base, ["rev-parse", "--show-toplevel"], budget)[1].strip() or base
            listed = git_text(top, ["ls-files", "--others", "--ignored", "--exclude-standard", "-z"], budget)[1].split("\0")
            for name in (n for n in listed if n):
                if is_secret_name(posixpath.basename(name)):
                    hits.append((name, None, "secret file name"))
                if with_content:
                    hits.extend(read_hits(os.path.join(top, name), name, budget))
            continue
        shown = path.replace("\\", "/")
        if is_secret_name(posixpath.basename(shown)) or secret_glob(shown):
            hits.append((shown, None, "secret file name"))
        if os.path.isdir(os.path.join(base, path)) and not os.path.islink(os.path.join(base, path)):
            listed = git_text(base, ["ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", path], budget)[1].split("\0")
            for name in (n for n in listed if n):
                if is_secret_name(posixpath.basename(name)):
                    hits.append((name, None, "secret file name"))
                if with_content:
                    hits.extend(read_hits(os.path.join(base, name), name, budget))
        if not with_content:
            continue
        for full in forced_files(base, path):
            try:
                name = os.path.relpath(full, base).replace("\\", "/")
            except ValueError:
                name = full.replace("\\", "/")
            if is_secret_name(os.path.basename(full)):
                hits.append((name, None, "secret file name"))
            hits.extend(read_hits(full, name, budget))
    return hits


def commit_scan(event, command):
    """("block", text, detail) | ("notice", text) | None for a command line that commits or force-adds."""
    plan = commit_plan(command)
    if not plan:
        return None
    mode, folders, forced = plan
    cwd = event.get("cwd") if isinstance(event.get("cwd"), str) and os.path.isdir(event.get("cwd")) else project_root()
    hits, skipped = [], None
    try:
        for folder in folders:
            found = commit_findings(os.path.normpath(os.path.join(cwd, folder)), mode)
            prefix = folder.replace("\\", "/").rstrip("/") + "/" if folder and folder != "." else ""
            hits.extend((prefix + p, ln, kind) for p, ln, kind in found or [])
    except ScanSkipped as why:
        skipped = str(why)
    try:
        hits.extend(forced_findings([(os.path.normpath(os.path.join(cwd, d)), path) for d, path in forced], bool(folders)))
    except ScanSkipped as why:
        skipped = skipped or str(why)
    if not hits and skipped:
        reason = message("secret-limit-size", notice=True) if skipped == "size" else message("secret-limit-git", notice=True)
        return "notice", message("secret-notice-limit", notice=True, reason=reason)
    if not hits:
        return None
    hits = sorted(set(hits), key=lambda h: (h[0], h[1] or 0, h[2]))
    where = lambda p, ln: "%s:%d" % (p, ln) if ln else p
    rows = [message("secret-commit-row", where=where(p, ln), kind=kind) for p, ln, kind in hits[:COMMIT_ROWS_SHOWN]]
    if len(hits) > COMMIT_ROWS_SHOWN:
        rows.append(message("secret-commit-more", rest=len(hits) - COMMIT_ROWS_SHOWN))
    detail = "; ".join("%s %s" % (where(p, ln), kind) for p, ln, kind in hits[:5])
    joined = "\n".join(rows)
    text = message("secret-commit", hits=joined) if mode else message("secret-add", hits=joined)
    return "block", text, detail
