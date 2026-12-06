#!/usr/bin/env python3
"""Claude Code hooks for the harness. Wired up in .claude/settings.json.

  python scripts/harness-hook.py md-guard   (PreToolUse, matcher Edit|Write)
  python scripts/harness-hook.py secret-guard   (PreToolUse, matcher Edit|Write)
  python scripts/harness-hook.py dispatch-check  (PreToolUse, matcher Agent)
  python scripts/harness-hook.py selfcheck  (SessionStart)
  python scripts/harness-hook.py guard      (PreToolUse, matcher Read|Grep|Glob|Bash|PowerShell)
  python scripts/harness-hook.py tool-failure  (PostToolUseFailure, matcher Read|Grep|Glob|Bash|PowerShell)
  python scripts/harness-hook.py block-report [--days N]  (by hand: summary of logs/guard-blocks.tsv and logs/tool-failures.tsv)

md-guard stops the creation of a new markdown file outside the known places and asks for a
decision (edit an existing document, register a new one, or skip). It never blocks edits to
a file that already exists. Line endings are not handled by a hook: .gitattributes (* text=auto) unifies them
inside the repository. dispatch-check reads the prompt of an
Agent call that starts with the implementation-dispatch marker and stops the call when one of
the eight blocks of the dispatch-implementer skill is missing. selfcheck prints a warning into the session
when the hooks above are not wired up or settings.json lacks the deny rules for the nameless agents (Agent(general-purpose), Agent(claude)), and prints one line about a HANDOFF.md note (written time, writing session, commits since; never the body); the shell command that calls it prints its own warning
when python itself is missing, since in that case none of these hooks can run.

secret-guard stops a write (Edit, Write, MultiEdit) to a secret file name (.env and .env.* but not the example kinds, *.pem, *.key, id_rsa
and its kin without .pub, credentials.json, *.p12, *.pfx) and a write whose new text holds a key value with a known prefix (AWS, GitHub,
Anthropic, OpenAI-style, Slack, Google, a private key block); a secret-like name given a long random-looking value is let through with a
note to the model (PreToolUse additionalContext). The same file names and key values are judged in guard: a Read, a Grep naming the file, or a
shell command that shows, hands on or writes a secret file is stopped, and a command that commits (git commit, git add && git commit,
commit -a, scripts/checkpoint-commit.sh) makes guard read what the commit would take in (git diff --cached, or git diff HEAD plus the
untracked files; at most 2 MB, then it passes with a note). A secret rule never writes the command or a value to the text or the log, only the
path and the kind. There is no exception list.

guard is one spawn for five checks: the secret rules above, a subagent reading INCIDENTS.md or anyone reading the old RUN_LOG.md, the PM showing the content of HANDOFF.md or running handoff.py clear (asked, not blocked: permissionDecision "ask"), an interpreter or a shell command writing an instruction
document or the hook code (scripts/harness-hook.py, scripts/harness_hook/; same rules, so its edit approval is the Edit rules of settings.json) (an inline interpreter includes cmd /c and cmd /k), a shell command that deletes one (rm, unlink, git rm without --cached; asked for both roles, rule protected-delete-ask, after every block;
folders are not judged beyond what the write matching counts: .claude/agents and .claude/skills and what is under them), and a third identical attempt after two failures (state in a per-session file in the temp dir). A Bash command is split
into commands respecting quotes and heredocs, and each command is judged by what it does with the file (a count, a copy, a commit
message or a grep pattern does not show it). The shell judgment does not resolve functions, case, eval or variables set by another
command, and it cannot stop a bypass that redirects output to a file and then reads that file. A script file that is written and then run is not seen either, and the PowerShell tool is wired to guard: the rules above read its command as a POSIX shell (named parameters such as -Path and [IO.File]:: are not seen by them, but the secret rules know Set-Content, Add-Content, Out-File and the like), and one rule of its own,
protected-powershell, reads it as PowerShell statements (split at ; newline && || outside quotes and comments): a statement that names an instruction document or hook code (a mention counts, like python -c) passes only as a read (a read cmdlet or alias, git, a harness tool: the read list is one constant in
scripts/harness_hook/shell.py), asks as a one-stage Remove-Item/del/ri/erase (rule protected-delete-ask, like rm), and is blocked otherwise; a block in any statement wins over the ask; indirect paths (a name built at run time) are not judged. Every block adds a row to logs/guard-blocks.tsv (rule id, role, command head; the path and kind for the secret rules).

Exit code 2 blocks the tool call and sends stderr to the model. Any internal error exits 0:
a broken hook must not stop work.

The words a hook says to the model or the user live in .claude/hook-messages.md, one "## name" section each; the code only asks for a
name and fills the blanks. A missing file, name or failing fill gives a short default text and never changes the verdict.
"""
import os
import sys

# The parts live in scripts/harness_hook/, next to this file. Not the project root, not the current folder.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def __getattr__(name):
    """test-harness-hook.py loads this file as a module and calls redact(); the name is served from its new place."""
    if name == "redact":
        from harness_hook.secret_patterns import redact
        return redact
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "selfcheck":
        import glob
        import importlib
        for path in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness_hook", "*.py"))):
            part = os.path.basename(path)[:-3]
            if part != "__init__":
                importlib.import_module("harness_hook." + part)  # a broken part stops here: exit 1, and settings.json's `|| echo` warns
        from harness_hook.modes import selfcheck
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
        from harness_hook.modes import block_report
        return block_report(days)
    # Imported outside the try, like the old single file that failed as a whole: a part that does not compile exits 1 (settings.json's `|| echo` warns), not a silent pass.
    from harness_hook import modes
    from harness_hook.common import read_event
    try:
        event = read_event()
        if mode == "md-guard":
            return modes.md_guard(event)
        if mode == "secret-guard":
            return modes.secret_guard(event)
        if mode == "dispatch-check":
            return modes.dispatch_check(event)
        if mode == "guard":
            return modes.guard(event)
        if mode == "tool-failure":
            return modes.tool_failure(event)
    except Exception as error:  # a hook failure must never block the tool call
        sys.stderr.write("harness-hook %s: %r\n" % (mode, error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
