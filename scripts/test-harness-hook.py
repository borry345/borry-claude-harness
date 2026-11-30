#!/usr/bin/env python3
"""Tests for scripts/harness-hook.py: runs it as a subprocess with crafted events in a temp project.

  python scripts/test-harness-hook.py

Prints "N passed, M failed"; exit code 1 on any failure.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import stat
import uuid

HOOK = os.environ.get("HARNESS_HOOK_UNDER_TEST") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness-hook.py")
MESSAGES_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "hook-messages.md")
MESSAGES_REL = os.path.join(".claude", "hook-messages.md")
PASSED = FAILED = 0


def put_messages(project):
    """The one place that gives a temp project the real message file (every test project needs it; a test about its absence skips it)."""
    path = os.path.join(project, MESSAGES_REL)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        shutil.copyfile(MESSAGES_SRC, path)


def run(mode, event, project, raw=None, extra_env=None, messages=True):
    if messages:
        put_messages(project)
    env = dict(os.environ, CLAUDE_PROJECT_DIR=project, **(extra_env or {}))
    data = raw if raw is not None else json.dumps(event, ensure_ascii=False).encode("utf-8")
    p = subprocess.run([sys.executable, HOOK, mode], input=data, capture_output=True, env=env, cwd=project)
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")


def time_stamp(seconds_ago):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - seconds_ago))


def check(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
    else:
        FAILED += 1
        print("FAIL: %s %s" % (name, detail))


def rows(project, name):
    try:
        with open(os.path.join(project, "logs", name), encoding="utf-8") as f:
            return [l.rstrip("\n").split("\t") for l in f]
    except OSError:
        return []


def load_json_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def context_of(stdout):
    try:
        return json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
    except (ValueError, KeyError):
        return None


MSG_REPEAT = "같은 호출이 2회 연속 실패했습니다 — 다시 시도하지 말고 원인을 사용자에게 보고하세요"
MSG_REPEAT_SUB = "같은 호출이 2회 연속 실패했습니다 — 다시 시도하거나 명령을 바꿔 우회하지 말고, 두 실패의 출력을 근거로 BLOCKED로 보고하세요"
MSG_RUNLOG = "INCIDENTS.md는 PM 전용입니다 — 필요한 내용은 PM에게 요청하세요"
MSG_OLDLOG = "RUN_LOG.md는 2026-11-21 이전의 실행 기록이라 읽지 않습니다 — 사고는 INCIDENTS.md, 결정은 기획 문서(하네스 자체는 커밋 메시지)를 보세요\n옛 항목이 꼭 필요하면 사용자에게 그 부분을 요청하세요"
MSG_INCDIRECT = "INCIDENTS.md는 직접 열지 않습니다 — python scripts/incidents.py list(전문은 list --full)로 보고, add·again·close로 고칩니다"
MSG_PMDOC = "이 문서는 PM용이라 하위 에이전트는 읽지 않습니다 — 호출한 쪽의 지시와 자기 정의 파일을 따르세요\n꼭 필요한 내용이 있으면 보고에 적어 PM에게 요청하세요"
MSG_PROTECTED = "지시 문서는 셸이나 스크립트로 고칠 수 없습니다 — Edit·Write 도구로 고치세요(사용자 승인 창이 뜹니다)"

FULL_PROMPT = "[구현 디스패치]\n" + "\n".join("## " + h for h in
              ["역할", "파일 소유권", "검증 재현성", "결정성", "기준선", "금지", "보고 형식", "읽기 범위"])


def main():
    sys.stdout.reconfigure(errors="replace")  # a failure line with Korean text must not crash a cp949 console
    project = tempfile.mkdtemp(prefix="hooktest-")
    sid = "t-" + uuid.uuid4().hex
    state_file = os.path.join(tempfile.gettempdir(), "harness-hook-%s.json" % sid)
    n = [0]

    def ev(tool, inp, **extra):
        n[0] += 1
        d = {"session_id": sid, "cwd": project, "tool_name": tool, "tool_input": inp, "tool_use_id": "tu%d" % n[0]}
        d.update(extra)
        return d

    try:
        # --- existing modes ---
        code, _, err = run("dispatch-check", ev("Agent", {"prompt": "[구현 디스패치]\n## 역할", "description": "x", "subagent_type": "g"}), project)
        check("dispatch-check blocks missing blocks", code == 2 and "디스패치 검사" in err, err)
        check("blocked dispatch writes no dispatch.tsv", not os.path.exists(os.path.join(project, "logs", "dispatch.tsv")))
        code, out, _ = run("dispatch-check", ev("Agent", {"prompt": FULL_PROMPT, "description": "impl", "subagent_type": "g"}), project)
        check("dispatch-check passes full prompt", code == 0 and out == "")
        code, _, _ = run("dispatch-check", ev("Agent", {"prompt": "just research", "description": "r", "subagent_type": "Explore"}), project)
        check("dispatch-check ignores non-marker", code == 0)
        newmd = os.path.join(project, "NOTES.md")
        code, _, err = run("md-guard", ev("Write", {"file_path": newmd}), project)
        check("md-guard blocks unregistered md", code == 2 and "md 가드" in err)
        check("md-guard message points plans to open_items", "open_items의 계획으로" in err and "만들지 않거나 .scratch/" not in err)
        code, _, _ = run("md-guard", ev("Write", {"file_path": os.path.join(project, "SPEC.md")}), project)
        check("md-guard allows root doc", code == 0)
        code, _, _ = run("md-guard", ev("Write", {"file_path": os.path.join(project, "INCIDENTS.md")}), project)
        check("md-guard allows new INCIDENTS.md", code == 0)
        code, _, err = run("md-guard", ev("Write", {"file_path": os.path.join(project, "RUN_LOG.md")}), project)
        check("md-guard blocks new RUN_LOG.md", code == 2 and "md 가드" in err)
        code, _, _ = run("md-guard", None, project, raw=b"not json")
        check("bad stdin fails open", code == 0)

        # --- dispatch-check writes no record and never warns about attempts ---
        for i in range(1, 5):
            code, out, _ = run("dispatch-check", ev("Agent", {"prompt": "q", "description": "same job", "subagent_type": "Explore",
                               "model": "haiku", "run_in_background": True}), project)
            check("repeat call %d passes silently" % i, code == 0 and out == "", out)
        check("dispatch-check writes no dispatch.tsv", not os.path.exists(os.path.join(project, "logs", "dispatch.tsv")))

        # --- F3a INCIDENTS (PM only) ---
        sub = {"agent_id": "ag1", "agent_type": "Explore"}
        cases = [("Read", {"file_path": "C:\\p\\INCIDENTS.md"}), ("Grep", {"pattern": "x", "path": "INCIDENTS.md"}),
                 ("Glob", {"pattern": "**/incidents.md"}), ("Bash", {"command": "tail -5 INCIDENTS.md"})]
        for tool, inp in cases:
            code, _, err = run("guard", ev(tool, inp, **sub), project)
            check("subagent %s INCIDENTS blocked" % tool, code == 2 and MSG_RUNLOG in err, err)
            code, _, err = run("guard", ev(tool, inp), project)
            if tool == "Glob":  # a file listing shows no content
                check("main %s INCIDENTS allowed" % tool, code == 0, err)
            else:
                check("main %s INCIDENTS blocked (incidents-direct)" % tool, code == 2 and MSG_INCDIRECT in err.replace("\r\n", "\n") and MSG_RUNLOG not in err, err)

        # --- PM opening INCIDENTS.md directly: the same strictness as the old RUN_LOG.md (only commands known to print content) ---
        def inc_blocked(label, tool, inp):
            code, _, err = run("guard", ev(tool, inp), project)
            check("main %s INCIDENTS direct blocked: %s" % (tool, label), code == 2 and MSG_INCDIRECT in err.replace("\r\n", "\n"), err)

        def inc_allowed(label, tool, inp):
            code, _, err = run("guard", ev(tool, inp), project)
            check("main %s INCIDENTS direct allowed: %s" % (tool, label), code == 0, err)

        inc_blocked("read", "Read", {"file_path": "C:\\p\\INCIDENTS.md"})
        inc_blocked("read lower", "Read", {"file_path": "/p/incidents.md"})
        inc_blocked("grep path", "Grep", {"pattern": "x", "path": "INCIDENTS.md"})
        inc_blocked("grep glob", "Grep", {"pattern": "x", "glob": "INCIDENTS.md"})
        for c in ["cat INCIDENTS.md", "head -5 INCIDENTS.md", "tail -n 3 INCIDENTS.md", "sed -n 1,5p INCIDENTS.md", "grep -n x INCIDENTS.md",
                  "type INCIDENTS.md", "Get-Content INCIDENTS.md", "git diff INCIDENTS.md", "git show HEAD:INCIDENTS.md", "git log -p -- INCIDENTS.md",
                  "git add . && cat INCIDENTS.md", "python -c \"print(open('INCIDENTS.md').read())\"", "cat C:\\p\\INCIDENTS.md"]:
            inc_blocked(c[:30], "Bash", {"command": c})
        inc_allowed("grep repo", "Grep", {"pattern": "INCIDENTS"})
        inc_allowed("grep dir", "Grep", {"pattern": "INCIDENTS", "path": "."})
        inc_allowed("grep summary file", "Grep", {"pattern": "x", "path": "INCIDENTS_SUMMARY.md"})
        inc_allowed("read summary file", "Read", {"file_path": "/p/INCIDENTS_SUMMARY.md"})
        for c in ["python scripts/incidents.py list", "python scripts/incidents.py list --full", "python scripts/incidents.py add <<'EOF'\nx\nEOF",
                  "python scripts/incidents.py again 3", "python scripts/incidents.py close 3", "git add INCIDENTS.md", "git status", "git status --short INCIDENTS.md",
                  "git commit -m \"update INCIDENTS.md\"", "git diff --stat INCIDENTS.md", "git diff --stat", "git log --oneline -- INCIDENTS.md",
                  "ls INCIDENTS.md", "wc -l INCIDENTS.md", "test -f INCIDENTS.md", "cat INCIDENTS_SUMMARY.md", "cat DESIGN_NOTES.md", "cp INCIDENTS.md .scratch/i.bak"]:
            inc_allowed(c[:34].replace("\n", " "), "Bash", {"command": c})
        code, _, err = run("guard", ev("Read", {"file_path": "/p/INCIDENTS.md"}, **sub), project)
        check("subagent INCIDENTS keeps the incidents message", code == 2 and MSG_RUNLOG in err and MSG_INCDIRECT not in err, err)
        code, _, err = run("guard", ev("Bash", {"command": "cat INCIDENTS.md"}, **sub), project)
        check("subagent cat INCIDENTS keeps the incidents message", code == 2 and MSG_RUNLOG in err and MSG_INCDIRECT not in err, err)
        code, _, err = run("guard", ev("Bash", {"command": "python scripts/incidents.py close 3"}, **sub), project)
        check("subagent incidents write keeps its own rule", code == 2 and MSG_INCDIRECT not in err, err)
        code, _, err = run("guard", ev("Bash", {"command": "python scripts/incidents.py list"}, **sub), project)
        check("subagent incidents list passes as before", code == 0, err)
        code, _, err = run("guard", ev("Bash", {"command": "cat INCIDENTS.md"}), project)
        check("incidents-direct block is logged as pm / incidents-direct",
              code == 2 and any(r[2] == "pm" and r[5] == "incidents-direct" for r in rows(project, "guard-blocks.tsv")), str(rows(project, "guard-blocks.tsv")[-3:]))
        code, _, _ = run("guard", ev("Read", {"file_path": "/p/SPEC.md"}, **sub), project)
        check("subagent reads other file", code == 0)

        # --- F3a1 old RUN_LOG (nobody reads it) ---
        def old_blocked(label, tool, inp):
            for who, extra in (("main", {}), ("subagent", sub)):
                code, _, err = run("guard", ev(tool, inp, **extra), project)
                check("%s %s old log blocked: %s" % (who, tool, label), code == 2 and MSG_OLDLOG in err.replace("\r\n", "\n"), err)

        def old_allowed(label, tool, inp):
            code, _, err = run("guard", ev(tool, inp), project)
            check("main %s old log allowed: %s" % (tool, label), code == 0, err)

        old_blocked("read", "Read", {"file_path": "C:\\p\\RUN_LOG.md"})
        old_blocked("read lower", "Read", {"file_path": "/p/run_log.md"})
        old_blocked("grep path", "Grep", {"pattern": "x", "path": "RUN_LOG.md"})
        old_blocked("grep path abs", "Grep", {"pattern": "x", "path": "C:\\p\\RUN_LOG.md"})
        old_blocked("grep glob", "Grep", {"pattern": "x", "glob": "RUN_LOG.md"})
        for c in ["cat RUN_LOG.md", "head -5 RUN_LOG.md", "tail -n 3 RUN_LOG.md", "less RUN_LOG.md", "more RUN_LOG.md",
                  "type RUN_LOG.md", "sed -n 1,5p RUN_LOG.md", "awk 'NR<3' RUN_LOG.md", "grep -n x RUN_LOG.md",
                  "rg x RUN_LOG.md", "findstr x RUN_LOG.md", "Get-Content RUN_LOG.md", "git diff RUN_LOG.md",
                  "git show HEAD:RUN_LOG.md", "git add . && cat RUN_LOG.md", "python -c \"print(open('RUN_LOG.md').read())\"",
                  "python3 x.py RUN_LOG.md", "node -e \"require('fs').readFileSync('RUN_LOG.md')\"", "cat C:\\p\\RUN_LOG.md"]:
            old_blocked(c[:30], "Bash", {"command": c})
        old_allowed("grep repo", "Grep", {"pattern": "RUN_LOG"})
        old_allowed("grep dir", "Grep", {"pattern": "RUN_LOG", "path": "."})
        old_allowed("glob", "Glob", {"pattern": "**/RUN_LOG.md"})
        for c in ["git add RUN_LOG.md", "git diff --stat", "git diff --stat RUN_LOG.md", "git status", "git mv RUN_LOG.md OLD.md",
                  "ls RUN_LOG.md", "wc -l RUN_LOG.md", "git commit -m \"update RUN_LOG.md head\"", "cat DESIGN_NOTES.md",
                  "git show --stat HEAD", "wc -l RUN_LOG.md | head -1"]:
            old_allowed(c[:30], "Bash", {"command": c})
        code, _, _ = run("guard", ev("Read", {"file_path": "/p/SPEC.md"}), project)
        check("main reads other file", code == 0)

        # --- F3a2 PM-only documents (HANDOFF) ---
        pmcases = [("Read", {"file_path": "C:\\p\\HANDOFF.md"}), ("Read", {"file_path": "/p/handoff.md"}),
                   ("Grep", {"pattern": "x", "path": "HANDOFF.md"}), ("Glob", {"pattern": "**/HANDOFF.md"}),
                   ("Bash", {"command": "cat HANDOFF.md"})]
        for tool, inp in pmcases:
            name = [v for v in inp.values() if "andoff" in v.lower() or "HANDOFF" in v][0]
            code, _, err = run("guard", ev(tool, inp, **sub), project)
            check("subagent %s %s blocked" % (tool, name), code == 2 and MSG_PMDOC in err.replace("\r\n", "\n"), err)
            code, _, _ = run("guard", ev(tool, inp), project)
            check("main %s %s allowed" % (tool, name), code == 0)
        code, _, _ = run("guard", ev("Read", {"file_path": "/p/CODING_GUIDE.md"}, **sub), project)
        check("subagent reads CODING_GUIDE", code == 0)
        code, _, _ = run("guard", ev("Read", {"file_path": "/p/CLAUDE.md"}, **sub), project)
        check("subagent reads CLAUDE", code == 0)
        code, _, err = run("guard", ev("Read", {"file_path": "/p/INCIDENTS.md"}, **sub), project)
        check("INCIDENTS keeps its own message", code == 2 and MSG_RUNLOG in err and MSG_PMDOC not in err, err)
        code, _, err = run("guard", ev("Read", {"file_path": "/p/RUN_LOG.md"}, **sub), project)
        check("old RUN_LOG keeps its own message", code == 2 and MSG_OLDLOG in err.replace("\r\n", "\n") and MSG_PMDOC not in err and MSG_RUNLOG not in err, err)

        # --- F3b interpreter vs instruction document ---
        bad = ["python -c \"open('CODING_GUIDE.md','w').write('x')\"", "python3 - <<'EOF'\nopen('CLAUDE.md','a')\nEOF",
               "node -e \"fs.writeFileSync('.claude\\\\agents\\\\x.md','')\"", "perl -pi -e 's/a/b/' HANDOFF.md",
               "bash -c 'echo hi > .claude/settings.json'", "powershell -Command \"Set-Content .claude/skills/a/SKILL.md x\"",
               "py -3 -c \"open('coding_guide.md','w')\""]
        for c in bad:
            code, _, err = run("guard", ev("Bash", {"command": c}), project)
            check("blocks: %s" % c[:40], code == 2 and MSG_PROTECTED in err, err)
        code, _, _ = run("guard", ev("Bash", {"command": bad[0]}, **sub), project)
        check("subagent also blocked", code == 2)
        good = ["cat CLAUDE.md", "grep -n x CODING_GUIDE.md", "head -20 HANDOFF.md", "git diff .claude/settings.json",
                "wc -l CODING_GUIDE.md", "python scripts/lint-harness.py", "python -c \"print(1)\"",
                "git commit -m \"$(cat <<'EOF'\nupdate CLAUDE.md\nEOF\n)\"", "ls .claude/skills/"]
        for c in good:
            code, _, _ = run("guard", ev("Bash", {"command": c}), project)
            check("passes: %s" % c[:40].replace("\n", " "), code == 0)

        # --- guard: commands are split respecting quotes and heredocs, and judged by what they do with the file ---
        def verdict(cmd, who="main", tool="Bash"):
            inp = cmd if isinstance(cmd, dict) else {"command": cmd}
            code, _, err = run("guard", ev(tool, inp, **(sub if who == "sub" else {})), project)
            return code, err

        def blocked(label, cmd, who="main", tool="Bash"):
            code, err = verdict(cmd, who, tool)
            check("%s blocked (%s): %s" % (who, tool, label), code == 2, err)

        def allowed(label, cmd, who="main", tool="Bash"):
            code, err = verdict(cmd, who, tool)
            check("%s allowed (%s): %s" % (who, tool, label), code == 0, err)

        # separators inside quotes do not split (the old splitter cut `grep -n "A\|B" RUN_LOG.md` inside the pattern)
        for c in ['grep -n "A\\|B\\|C" RUN_LOG.md | head', "grep -n 'a;b' RUN_LOG.md", 'grep -n "x & y" RUN_LOG.md | tail -3',
                  "sed -n '1,3p;5p' RUN_LOG.md", "grep -n -e 'a|b' -e c RUN_LOG.md", 'echo "a | b" && cat RUN_LOG.md',
                  'git status; grep -n "^## \\|^### " RUN_LOG.md | tail -20']:
            blocked("quoted separator: " + c[:40], c)
            blocked("quoted separator: " + c[:40], c, "sub")
        allowed("quoted text only", 'echo "x; cat RUN_LOG.md"')
        allowed("quoted pipe text only", "echo 'a | cat RUN_LOG.md | b'")
        # heredoc bodies are data for the command they feed
        allowed("heredoc data to cat", "cat <<'EOF'\ncat RUN_LOG.md\nEOF")
        allowed("heredoc written to a script file", "cat > .scratch/x.py <<'EOF'\nopen(\"RUN_LOG.md\").read()\nEOF\npython -I .scratch/x.py")
        allowed("commit message heredoc", "git commit -m \"$(cat <<'EOF'\nupdate RUN_LOG.md; cat RUN_LOG.md | head\nEOF\n)\"")
        allowed("append into the log through a redirect", "cat >> RUN_LOG.md <<'EOF'\nnew entry\nEOF")
        blocked("sh heredoc is a script of commands", "bash <<'EOF'\ncat RUN_LOG.md\nEOF")
        blocked("unquoted heredoc runs its substitution", "cat <<EOF\n$(cat RUN_LOG.md)\nEOF")
        blocked("substitution inside double quotes", 'echo "$(cat RUN_LOG.md)"')
        blocked("backticks inside double quotes", 'echo "`head -3 RUN_LOG.md`"')
        blocked("sh -c string", "bash -c 'cat RUN_LOG.md'")
        allowed("sh -c string that only counts", "bash -c 'wc -l RUN_LOG.md'")
        blocked("env wrapper", "env -u X cat RUN_LOG.md")
        blocked("after a heredoc", "cat <<'EOF' > /dev/null\nx\nEOF\ncat RUN_LOG.md")
        # commands that do not reveal content pass
        for c in ["wc -l RUN_LOG.md", "ls -la RUN_LOG.md", "test -f RUN_LOG.md && echo yes", "[ -s RUN_LOG.md ] && echo yes",
                  "stat RUN_LOG.md", "cmp RUN_LOG.md .scratch/RUN_LOG.bak", "diff -q RUN_LOG.md .scratch/b.md", "cp RUN_LOG.md .scratch/RUN_LOG.bak",
                  "mv RUN_LOG.md .scratch/old.md", "git add RUN_LOG.md", "git commit -m 'RUN_LOG.md update'", "git status --short RUN_LOG.md",
                  "git mv RUN_LOG.md OLD.md", "git rm --cached RUN_LOG.md", "git ls-files RUN_LOG.md", "git check-ignore RUN_LOG.md",
                  "git log --oneline -- RUN_LOG.md", "git log --stat -3 -- RUN_LOG.md", "git log --name-only -- RUN_LOG.md",
                  "git diff --name-status HEAD -- RUN_LOG.md", "git -C . diff --stat RUN_LOG.md", "grep -c x RUN_LOG.md", "grep -l x RUN_LOG.md",
                  "grep -rn 'RUN_LOG.md' README.md DESIGN_NOTES.md", "grep -e 'RUN_LOG.md' DESIGN_NOTES.md", "rg 'RUN_LOG.md' scripts",
                  "sed -n '/RUN_LOG.md/p' README.md", "awk '/RUN_LOG.md/' README.md", "sed -i 's/RUN_LOG.md/x/' README.md",
                  "sed -i.bak 's/a/b/' RUN_LOG.md", "echo 'see RUN_LOG.md' > .scratch/n.txt", "printf '%s\\n' RUN_LOG.md",
                  "claude -p 'read RUN_LOG.md and summarise'", "env -u CLAUDECODE claude -p \"open RUN_LOG.md\" | tail -3",
                  "cat RUN_LOG.md > .scratch/copy.md", "git show HEAD:RUN_LOG.md > .scratch/old.md", "cat RUN_LOG.md 2>&1 > /dev/null",
                  "find . -name RUN_LOG.md", "git commit -q -F .scratch/msg.txt && git log --oneline -1 -- RUN_LOG.md"]:
            allowed("no content: " + c[:44], c)
        # content printers with the file as operand stay blocked
        for c in ["cat RUN_LOG.md", "head -5 RUN_LOG.md", "tail -n 3 RUN_LOG.md", "sed -n 1,5p RUN_LOG.md", "sed -n -e 1p RUN_LOG.md",
                  "awk 'NR<3' RUN_LOG.md", "grep -n x RUN_LOG.md", "grep -e x RUN_LOG.md", "grep -rn x --include=RUN_LOG.md .", "rg x RUN_LOG.md",
                  "rg -g RUN_LOG.md x", "type RUN_LOG.md", "more RUN_LOG.md", "less RUN_LOG.md", "cat < RUN_LOG.md", "cat ./RUN_LOG.md ../x.md",
                  "git diff RUN_LOG.md", "git diff HEAD~1 -- RUN_LOG.md", "git show HEAD:RUN_LOG.md", "git log -p -- RUN_LOG.md",
                  "git blame RUN_LOG.md", "git -C . show HEAD~2:RUN_LOG.md", "cp RUN_LOG.md /dev/stdout", "cat RUN_LOG.md 2>/dev/null | head",
                  "cd x && cat RUN_LOG.md", "F=RUN_LOG.md; cat $F", "for f in a.md RUN_LOG.md; do cat \"$f\"; done", "xargs -I{} cat {} RUN_LOG.md",
                  "python -c \"print(open('RUN_LOG.md').read())\"", "python x.py RUN_LOG.md", "python -I .scratch/pm/eol_check.py A.md RUN_LOG.md",
                  "node -e \"require('fs').readFileSync('RUN_LOG.md')\""]:
            blocked("printer: " + c[:44], c)
        blocked("stdout-bound output redirect to stderr still shows", "cat RUN_LOG.md >&2")
        # the harness's own tools may take a document as an argument; other scripts may not
        for c in ["python scripts/lint-harness.py --slugs HANDOFF.md", "python -I scripts/lint-harness.py RUN_LOG.md",
                  "python scripts/incidents.py list --full HANDOFF.md", "python scripts/split-doc.py HANDOFF.md --dry-run",
                  "python scripts/harness-hook.py selfcheck HANDOFF.md", "python scripts/test-harness-hook.py HANDOFF.md",
                  "python scripts/test-split-doc.py RUN_LOG.md", "cd /x/borry-claude-harness && python /x/borry-claude-harness/scripts/lint-harness.py HANDOFF.md RUN_LOG.md",
                  "python scripts/incidents.py list <<'EOF'\nHANDOFF.md mentioned in a body\nEOF", "bash scripts/checkpoint-commit.sh 'msg about RUN_LOG.md'"]:
            allowed("harness tool: " + c[:50].replace("\n", " "), c)
            allowed("harness tool: " + c[:50].replace("\n", " "), c, "sub")
        # incidents.py writes are the PM's: a subagent is stopped by the incidents-write rule, the PM passes
        for c in ["python3 ./scripts/incidents.py add HANDOFF.md", "python scripts/incidents.py add <<'EOF'\nHANDOFF.md mentioned in a body\nEOF"]:
            allowed("harness tool (PM): " + c[:50].replace("\n", " "), c)
        for c in ["python .scratch/lint-harness.py HANDOFF.md", "python tools/incidents.py HANDOFF.md", "python scripts/other.py HANDOFF.md",
                  "python scripts/lint-harness.py && python .scratch/x.py HANDOFF.md"]:
            blocked("not a harness tool: " + c[:50], c, "sub")
        blocked("harness tool name elsewhere is no pass", "python -c \"print(open('HANDOFF.md').read())\" scripts/lint-harness.py", "sub")
        # subagents and the PM-only documents: the same per-command judgement
        for c in ["wc -l HANDOFF.md CODING_GUIDE.md", "ls HANDOFF.md", "git add HANDOFF.md", "git commit -m 'HANDOFF.md fix'",
                  "grep -n 'HANDOFF.md' README.md", "cp HANDOFF.md .scratch/h.md", "sed -i 's/HANDOFF.md/x/' README.md",
                  "echo 'see INCIDENTS.md'", "cmp HANDOFF.md .scratch/h.md", "git log --oneline -- INCIDENTS.md", "test -f INCIDENTS.md",
                  "claude -p 'read HANDOFF.md'", "mkdir -p x && cp DESIGN_NOTES.md x/"]:
            allowed("sub no content: " + c[:44], c, "sub")
        for c in ["cat HANDOFF.md", "head -20 HANDOFF.md", "grep -n x HANDOFF.md", "./show.sh HANDOFF.md",
                  "F=\"CLAUDE.md HANDOFF.md CODING_GUIDE.md\"; grep -n x $F", "git show HEAD:HANDOFF.md", "od -c HANDOFF.md"]:
            blocked("sub printer: " + c[:44].replace("\n", " "), c, "sub")
            allowed("PM may: " + c[:44].replace("\n", " "), c)
        for c in ["sed -n 1,9p INCIDENTS.md", "cat a.md | head; tail INCIDENTS.md"]:  # the PM does not open INCIDENTS.md either (incidents-direct)
            blocked("sub printer: " + c[:44].replace("\n", " "), c, "sub")
            blocked("PM may not: " + c[:44].replace("\n", " "), c)
        for c in ["python -c \"open('HANDOFF.md')\"", "python - <<'EOF'\nprint(open('HANDOFF.md').read())\nEOF"]:
            blocked("sub script mentioning a PM document: " + c[:30].replace("\n", " "), c, "sub")
        # the PM may still run a heredoc script that touches the old log (appending); it was never judged inside heredocs
        allowed("PM heredoc script for the old log", "python -I - <<'EOF'\nopen('RUN_LOG.md','a').write('x')\nEOF")
        # Grep and Glob tools: the target counts, the search pattern does not
        allowed("grep pattern names the log", {"pattern": "RUN_LOG.md|x", "path": "DESIGN_NOTES.md"}, "main", "Grep")
        allowed("grep pattern names the log, directory path", {"pattern": "RUN_LOG\\.md", "path": "."}, "main", "Grep")
        blocked("grep path is the log", {"pattern": "x", "path": "C:\\p\\RUN_LOG.md"}, "main", "Grep")
        blocked("grep glob is the log", {"pattern": "x", "glob": "RUN_LOG.md"}, "main", "Grep")
        allowed("sub grep pattern names a PM document", {"pattern": "HANDOFF.md", "path": "DESIGN_NOTES.md"}, "sub", "Grep")
        allowed("sub grep pattern names INCIDENTS", {"pattern": "INCIDENTS\\.md|HANDOFF.md", "glob": "*.md"}, "sub", "Grep")
        blocked("sub grep path is a PM document", {"pattern": "x", "path": "HANDOFF.md"}, "sub", "Grep")
        blocked("sub grep glob brace list holds one", {"pattern": "x", "glob": "{CLAUDE.md,HANDOFF.md}"}, "sub", "Grep")
        blocked("sub glob tool names INCIDENTS", {"pattern": "**/INCIDENTS.md"}, "sub", "Glob")

        # --- protected write: the same reasoning, and fixtures in temp folders are not the real documents ---
        for c in ["git commit -m 'fix CLAUDE.md' && python -c \"print(1)\"", "git add .claude/settings.json && python -c \"print(1)\"",
                  "python scripts/lint-harness.py HANDOFF.md && python -c \"print(1)\"", "echo 'edit HANDOFF.md' | python -c \"import sys; print(sys.stdin.read())\"",
                  "cat CLAUDE.md | python -c \"import sys; print(len(sys.stdin.read()))\"", "grep -n x HANDOFF.md | sh -c 'wc -l'",
                  "P=$(mktemp -d); cd \"$P\" && printf 'x' > CLAUDE.md && python -c \"print(open('CLAUDE.md').read())\"",
                  "T=\"$TEMP/probe\"; mkdir -p \"$T\"; cd \"$T\" && printf 'x' > HANDOFF.md && python - <<'EOF'\nopen('HANDOFF.md','a').write('y')\nEOF",
                  "python - <<'EOF'\nopen('/tmp/fixture/CLAUDE.md','w').write('x')\nEOF",
                  "python -c \"open('C:/Users/u/AppData/Local/Temp/f/CODING_GUIDE.md','w')\"", "python -c \"open('.scratch/f/HANDOFF.md','w')\"",
                  "D=/c/Users/u/AppData/Local/Temp/z; python -c \"open('$D/.claude/settings.json','w')\""]:
            allowed("protected-write pass: " + c[:50].replace("\n", " "), c)
        for c in ["python -c \"open('CODING_GUIDE.md','w')\"", "python - <<'EOF'\nopen('CLAUDE.md','a')\nEOF", "git add x && python -c \"open('HANDOFF.md','w')\"",
                  "python -c \"open('/tmp/x','w')\"; python -c \"open('/home/u/proj/CLAUDE.md','w')\"", "T=/tmp/x; python -c \"open('$HOME/CLAUDE.md','w')\"",
                  "cd /tmp/x && cd /proj && python -c \"open('CLAUDE.md','w')\"", "sed -i 's/a/b/' HANDOFF.md && python -c \"print(1)\"",
                  "python -c \"print(1)\" > CLAUDE.md", "bash -c 'echo hi > ./docs/x/.claude/settings.json'"]:
            blocked("protected-write still blocks: " + c[:50].replace("\n", " "), c)
        # shell writes: the document must be the destination of the write (no inline interpreter needed)
        for c in ["echo x >> CODING_GUIDE.md", "echo x > CLAUDE.md", "cat > CODING_GUIDE.md <<'EOF'\nnew\nEOF", "printf 'x' 1> HANDOFF.md",
                  "echo x 2> .claude/settings.json", "echo x &> CLAUDE.md", "echo x | tee -a CLAUDE.md", "sed -i 's/a/b/' CODING_GUIDE.md",
                  "sed -i.bak -e 's/a/b/' .claude/skills/x/SKILL.md", "perl -pi.bak fix.pl HANDOFF.md", "cp .scratch/new.md CLAUDE.md",
                  "mv .scratch/new.md .claude/agents/tester.md", "install -m 644 .scratch/s.md .claude/skills/x/SKILL.md",
                  "cp -t .claude/skills/x/ .scratch/SKILL.md", "truncate -s 0 CODING_GUIDE.md", "dd if=.scratch/a of=CLAUDE.md",
                  "ln -sf .scratch/x CLAUDE.md", "F=CLAUDE.md; echo x > $F", "cd docs && echo x >> CLAUDE.md", "echo x > .scratch/../CLAUDE.md",
                  "git checkout -- CLAUDE.md", "git restore --source=HEAD~1 CODING_GUIDE.md", "mv CLAUDE.md .scratch/old.md"]:
            for who in ("main", "sub"):
                code, err = verdict(c, who)
                # a subagent may not even name HANDOFF.md (PM-only): that message is a block too
                pm_only = who == "sub" and re.search(r"handoff", c.lower())
                check("shell write blocks (%s): %s" % (who, c[:45].replace("\n", " ")),
                      code == 2 and (MSG_PROTECTED in err or (pm_only and MSG_PMDOC in err.replace("\r\n", "\n"))), err)
        for c in ["cat CLAUDE.md", "head -20 HANDOFF.md", "grep -n x HANDOFF.md > .scratch/hits.txt", "wc -l CODING_GUIDE.md",
                  "diff CLAUDE.md .scratch/CLAUDE.md", "git diff .claude/settings.json", "git log --oneline -- CLAUDE.md",
                  "cp CLAUDE.md .scratch/CLAUDE.md.bak", "cp CLAUDE.md CLAUDE.md.bak", "echo \"CLAUDE.md를 고쳤다\"", "git commit -m \"fix CLAUDE.md\"",
                  "git add CLAUDE.md .claude/settings.json", "python scripts/handoff.py written --session 9f0b4edb --file HANDOFF.md",
                  "git show HEAD:CLAUDE.md > .scratch/old.md", "sed -i 's/CLAUDE.md/x/' README.md", "printf x > /tmp/probe/CLAUDE.md",
                  "P=$(mktemp -d); cd \"$P\" && echo x > CLAUDE.md", "echo x 2>&1 | tee .scratch/out.txt", "ls .claude/skills/",
                  "cat a.md > .scratch/x.md 2>/dev/null", "python scripts/lint-harness.py CLAUDE.md > .scratch/lint.txt", "tee .scratch/a.txt < CLAUDE.md",
                  "git status --short CLAUDE.md", "git checkout main", "git checkout -b feature", "git restore --staged CLAUDE.md",
                  "P=$(cygpath -m \"$TEMP\")/probe; mkdir -p \"$P\" && cd \"$P\" && sed -i 's/a/b/' .claude/settings.json"]:
            for who in ("main", "sub"):
                if who == "sub" and re.search(r"handoff", c.lower()):
                    continue  # a subagent is blocked from naming PM-only documents by another rule
                code, err = verdict(c, who)
                check("shell write passes (%s): %s" % (who, c[:45]), code == 0, err)

        # --- guard-blocks.tsv: one row per block ---
        lp = tempfile.mkdtemp(prefix="hooklog-")
        try:
            lsid = "L-" + uuid.uuid4().hex[:12]

            def lev(tool, inp, **extra):
                d = {"session_id": lsid, "cwd": lp, "tool_name": tool, "tool_input": inp, "tool_use_id": "L" + uuid.uuid4().hex[:6]}
                d.update(extra)
                return d

            def lrun(tool, inp, **extra):
                return run("guard", lev(tool, inp, **extra), lp)

            code, _, _ = lrun("Bash", {"command": "wc -l RUN_LOG.md"})
            check("an allowed call writes no block row", code == 0 and rows(lp, "guard-blocks.tsv") == [])
            code, _, err = lrun("Bash", {"command": "cat\tRUN_LOG.md\n" + "x" * 300})
            r = rows(lp, "guard-blocks.tsv")
            check("first block writes a header row and one row", code == 2 and len(r) == 2 and r[0] == ["time", "session", "role", "agent_type", "tool", "rule", "detail"], str(r))
            row = r[1]
            check("row fields", len(row) == 7 and row[1] == lsid[:8] and row[2] == "pm" and row[3] == "" and row[4] == "Bash" and row[5] == "old-log"
                  and len(row[0]) == 19 and row[0][4] == "-" and row[0][10] == "T", str(row))
            check("row detail is flattened, starts with the command and is cut at 160", row[6].startswith("cat RUN_LOG.md x") and len(row[6]) == 160, repr(row[6][:30]) + str(len(row[6])))
            code, _, _ = lrun("Bash", {"command": "cat HANDOFF.md"}, agent_id="ag9", agent_type="Explore")
            code2, _, _ = lrun("Bash", {"command": "tail INCIDENTS.md"}, agent_id="ag9", agent_type="Explore")
            code3, _, _ = lrun("Bash", {"command": "python -c \"open('CLAUDE.md','w')\""})
            code4, _, _ = lrun("Read", {"file_path": "C:\\p\\RUN_LOG.md"}, agent_id="ag9", agent_type="Explore")
            code5, _, _ = lrun("Grep", {"pattern": "x", "path": "HANDOFF.md", "glob": "*.md"}, agent_id="ag8")
            r = rows(lp, "guard-blocks.tsv")
            check("all four checks block", (code, code2, code3, code4, code5) == (2, 2, 2, 2, 2))
            check("rule ids, roles and agent types", [(x[2], x[3], x[4], x[5]) for x in r[2:]] == [
                ("sub", "Explore", "Bash", "pm-doc"), ("sub", "Explore", "Bash", "incidents"), ("pm", "", "Bash", "protected-write"),
                ("sub", "Explore", "Read", "old-log"), ("sub", "", "Grep", "pm-doc")], str(r[2:]))
            check("file tools log the path, not content", r[5][6] == "C:\\p\\RUN_LOG.md" and r[6][6] == "HANDOFF.md *.md x", str(r[5:]))
            check("header is written once", [x[0] for x in r].count("time") == 1)
            # a repeat block logs too (needs two recorded failures of the same call)
            rep = {"command": "false-cmd"}
            for _ in range(2):
                lrun("Bash", rep)
                run("tool-failure", lev("Bash", rep, hook_event_name="PostToolUseFailure", error="Exit code 1\nboom", is_interrupt=False), lp)
            code, _, err = lrun("Bash", rep)
            r = rows(lp, "guard-blocks.tsv")
            check("repeat block logs rule repeat", code == 2 and r[-1][5] == "repeat" and r[-1][6] == "false-cmd", str(r[-1:]))
            try:
                os.remove(os.path.join(tempfile.gettempdir(), "harness-hook-%s.json" % lsid))
            except OSError:
                pass
        finally:
            shutil.rmtree(lp, ignore_errors=True)
        # logging must never break the hook: logs is a file, so it cannot be created
        lp2 = tempfile.mkdtemp(prefix="hooklog-")
        try:
            with open(os.path.join(lp2, "logs"), "w") as f:
                f.write("not a folder")
            code, _, err = run("guard", {"session_id": "L2", "tool_name": "Bash", "tool_input": {"command": "cat RUN_LOG.md"}, "tool_use_id": "z1"}, lp2)
            check("unwritable logs folder: still blocks with the message and no traceback", code == 2 and MSG_OLDLOG in err.replace("\r\n", "\n") and "Traceback" not in err, err)
            code, _, err = run("guard", {"session_id": "L2", "tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_use_id": "z2"}, lp2)
            check("unwritable logs folder: allowed call is silent", code == 0 and err == "", err)
        finally:
            shutil.rmtree(lp2, ignore_errors=True)

        # --- PowerShell tool: wired to guard and tool-failure in the settings, judged by the same rules ---
        real_settings = load_json_file(os.path.join(os.path.dirname(HOOK), "..", ".claude", "settings.json"))
        for event_name, mode in (("PreToolUse", "guard"), ("PostToolUseFailure", "tool-failure")):
            matchers = [g.get("matcher") for g in real_settings.get("hooks", {}).get(event_name, [])
                        if any(h.get("command", "").split()[-1] == mode for h in g.get("hooks", []))]
            check("settings: the %s matcher includes PowerShell" % mode, len(matchers) == 1 and set(matchers[0].split("|")) == {"Read", "Grep", "Glob", "Bash", "PowerShell"}, str(matchers))
        pproj = tempfile.mkdtemp(prefix="hookps-")
        psid = "ps-" + uuid.uuid4().hex
        try:
            def pev(tool, inp, **extra):
                n[0] += 1
                d = {"session_id": psid, "cwd": pproj, "tool_name": tool, "tool_input": inp, "tool_use_id": "pu%d" % n[0]}
                d.update(extra)
                return d

            code, _, err = run("guard", pev("PowerShell", {"command": "Get-Content RUN_LOG.md"}), pproj)
            check("PowerShell: the old log is closed", code == 2 and MSG_OLDLOG in err.replace("\r\n", "\n"), err)
            code, _, err = run("guard", pev("PowerShell", {"command": "gc INCIDENTS.md"}), pproj)
            check("PowerShell: INCIDENTS.md is closed to the PM", code == 2 and MSG_INCDIRECT in err, err)
            code, _, err = run("guard", pev("PowerShell", {"command": "python scripts/incidents.py add x"}, agent_id="ag9", agent_type="general-purpose"), pproj)
            check("PowerShell: a subagent may not write the incident queue", code == 2 and "사고 기록은 PM만 고칩니다" in err, err)
            code, _, err = run("guard", pev("PowerShell", {"command": "'x' > CLAUDE.md"}), pproj)
            check("PowerShell: a redirection into an instruction document is blocked", code == 2 and MSG_PROTECTED in err, err)
            code, _, err = run("guard", pev("PowerShell", {"command": "Set-Content CLAUDE.md x"}), pproj)
            check("PowerShell: a write cmdlet is not seen (known gap)", code == 0, err)
            code, _, err = run("guard", pev("PowerShell", {"command": "Get-ChildItem"}), pproj)
            check("PowerShell: an ordinary command passes", code == 0 and err == "", err)
            check("PowerShell: a block row keeps the command", any(r[4] == "PowerShell" and r[5] == "old-log" and r[6] == "Get-Content RUN_LOG.md" for r in rows(pproj, "guard-blocks.tsv")),
                  str(rows(pproj, "guard-blocks.tsv")))
            fcall = {"command": "Get-Item no-such-file"}
            for _ in range(2):
                run("guard", pev("PowerShell", fcall), pproj)
                code, out, _ = run("tool-failure", pev("PowerShell", fcall, error="not found", is_interrupt=False), pproj)
            check("PowerShell: two failures of the same call say so", code == 0 and context_of(out) == MSG_REPEAT, out)
            code, _, err = run("guard", pev("PowerShell", fcall), pproj)
            check("PowerShell: the third identical call is blocked", code == 2 and MSG_REPEAT in err, err)
            check("PowerShell: the failure row names the tool", any(r[3] == "PowerShell" for r in rows(pproj, "tool-failures.tsv")), str(rows(pproj, "tool-failures.tsv")))
        finally:
            shutil.rmtree(pproj, ignore_errors=True)
            try:
                os.remove(os.path.join(tempfile.gettempdir(), "harness-hook-%s.json" % psid))
            except OSError:
                pass

        # --- block-report ---
        rp = tempfile.mkdtemp(prefix="hookrep-")
        try:
            def report(*args):
                p = subprocess.run([sys.executable, HOOK, "block-report"] + list(args), capture_output=True, env=dict(os.environ, CLAUDE_PROJECT_DIR=rp), cwd=rp)
                return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")

            code, out, err = report()
            check("report without logs: one line, exit 0", code == 0 and out.startswith("기록 없음") and len(out.strip().splitlines()) == 1 and err == "", out + err)
            os.makedirs(os.path.join(rp, "logs"))
            with open(os.path.join(rp, "logs", "guard-blocks.tsv"), "w", encoding="utf-8", newline="\n") as f:
                f.write("time\tsession\trole\tagent_type\ttool\trule\tdetail\n")
                recent = time_stamp(0)
                old = time_stamp(40 * 86400)
                for cmd, role, at, rule in [('grep -n "x" RUN_LOG.md | head', "pm", "", "old-log"), ('grep -n "yy" RUN_LOG.md | head', "pm", "", "old-log"),
                                            ("sed -n 12,40p RUN_LOG.md", "pm", "", "old-log"), ("sed -n 7,9p RUN_LOG.md", "sub", "Explore", "old-log"),
                                            ("cat /c/Users/u/proj/HANDOFF.md", "sub", "Explore", "pm-doc"), ("python -c open('CLAUDE.md')", "pm", "", "protected-write")]:
                    f.write("\t".join([recent, "s1", role, at, "Bash", rule, cmd]) + "\n")
                f.write("\t".join([old, "s0", "pm", "", "Bash", "repeat", "ancient command"]) + "\n")
            with open(os.path.join(rp, "logs", "tool-failures.tsv"), "w", encoding="utf-8", newline="\n") as f:
                for k in range(3):
                    f.write("\t".join([recent, "main", "", "Bash", json.dumps({"command": "python scripts/x.py --n %d" % k}), "Exit code 1"]) + "\n")
                f.write("\t".join([recent, "ag1", "Explore", "Read", json.dumps({"file_path": "/nope/a.md"}), "File does not exist"]) + "\n")
            code, out, err = report()
            check("report: exit 0, fits one screen", code == 0 and err == "" and len(out.splitlines()) <= 45, out)
            check("report: totals", "차단 7건" in out and "반복 실패 4건" in out, out)
            check("report: counts per rule", "old-log" in out and "   4  old-log" in out and "   1  pm-doc" in out and "   1  protected-write" in out, out)
            check("report: per role and agent type", "   2  sub:Explore" in out and "   5  pm" in out, out)
            check("report: top command heads group digits and quotes", 'grep -n "..." RUN_LOG.md | head' in out and "   2  old-log" in out and "sed -n N,Np RUN_LOG.md" in out, out)
            check("report: failures by tool", "[반복 실패 - 도구별]" in out and "   3  Bash" in out.split("[반복 실패 - 도구별]")[1], out)
            check("report: failure command heads group", "   3  python .../x.py --n N" in out, out)
            code, out, err = report("--days", "7")
            check("report --days drops older rows", code == 0 and "차단 6건" in out and "최근 7일" in out and "ancient" not in out, out)
            check("report --days drops the old repeat rule", "repeat" not in out.split("[규칙별]")[1].split("[역할")[0], out)
            code, out, err = report("--days", "x")
            check("report: bad --days prints usage, exit 0", code == 0 and "사용법" in out, out)
            os.remove(os.path.join(rp, "logs", "tool-failures.tsv"))
            code, out, err = report()
            check("report: one log missing is fine", code == 0 and "반복 실패 0건" in out and "[반복 실패" not in out, out)
            # approval requests are counted apart from blocks
            with open(os.path.join(rp, "logs", "guard-blocks.tsv"), "w", encoding="utf-8", newline="\n") as f:
                f.write("time\tsession\trole\tagent_type\ttool\trule\tdetail\n")
                for rule, tool in (("old-log", "Bash"), ("handoff-ask", "Read"), ("handoff-ask", "PowerShell"), ("handoff-clear-ask", "Bash")):
                    f.write("\t".join([time_stamp(0), "s1", "pm", "", tool, rule, "x"]) + "\n")
            code, out, err = report()
            check("report: blocks and approval requests are counted apart", code == 0 and "차단 1건, 승인 요청 3건" in out, out)
            check("report: approval requests get their own rule table",
                  "[승인 요청 - 규칙별]" in out and "   2  handoff-ask" in out.split("[승인 요청 - 규칙별]")[1] and "   1  handoff-clear-ask" in out.split("[승인 요청 - 규칙별]")[1], out)
            check("report: the block tables leave the approval requests out", "handoff-ask" not in out.split("[승인 요청")[0] and "   1  Bash" in out and "PowerShell" not in out.split("[승인 요청")[0], out)
            with open(os.path.join(rp, "logs", "guard-blocks.tsv"), "w", encoding="utf-8", newline="\n") as f:
                f.write("time\tsession\trole\tagent_type\ttool\trule\tdetail\n" + "\t".join([time_stamp(0), "s1", "pm", "", "Read", "handoff-ask", "HANDOFF.md"]) + "\n")
            code, out, err = report()
            check("report: only approval requests", code == 0 and "차단 0건, 승인 요청 1건" in out and "[규칙별]" not in out and "[승인 요청 - 규칙별]" in out, out)
            with open(os.path.join(rp, "logs", "guard-blocks.tsv"), "w", encoding="utf-8") as f:
                f.write("time\tsession\trole\tagent_type\ttool\trule\tdetail\n")
            code, out, err = report()
            check("report: header-only log reads as no records", code == 0 and out.startswith("기록 없음"), out)
        finally:
            shutil.rmtree(rp, ignore_errors=True)

        # --- F1 repeated failure ---
        def fail(inp, tool="Bash", **extra):
            return run("tool-failure", ev(tool, inp, hook_event_name="PostToolUseFailure", error="Exit code 1\nboom", is_interrupt=False, **extra), project)

        def pre(inp, tool="Bash", **extra):
            return run("guard", ev(tool, inp, **extra), project)

        check("no state before first failure", not os.path.exists(state_file))
        A = {"command": "false"}
        pre(A)
        code, out, _ = fail(A)
        check("1st failure silent", code == 0 and out == "")
        pre(A)
        code, out, _ = fail(A)
        check("2nd failure says message", code == 0 and context_of(out) == MSG_REPEAT, out)
        fr = rows(project, "tool-failures.tsv")
        check("failure row", len(fr) == 1 and fr[0][1] == "main" and fr[0][3] == "Bash" and fr[0][5] == "Exit code 1" and "false" in fr[0][4], str(fr))
        code, _, err = pre(A)
        check("3rd identical attempt blocked", code == 2 and MSG_REPEAT in err, err)
        code, _, err = pre(A)
        check("still blocked on 4th", code == 2)
        code, _, _ = pre(A, **sub)
        check("other caller not blocked", code == 0)
        code, _, _ = pre({"command": "echo other"})
        check("different call allowed", code == 0)
        fail({"command": "echo other"})
        code, _, _ = pre(A)
        check("streak was reset by the different call", code == 0)
        # success between two identical failures resets
        B = {"command": "ls nothing"}
        pre(B)
        fail(B)
        pre(B)  # succeeds: no failure event follows
        pre(B)  # the guard sees a new attempt, previous had no failure -> streak reset
        code, out, _ = fail(B)
        check("fail, success, fail does not count as 2nd", out == "", out)
        # interrupt does not count
        C = {"command": "sleep 100"}
        pre(C)
        run("tool-failure", ev("Bash", C, error="Exit code 130", is_interrupt=True), project)
        pre(C)
        code, out, _ = fail(C)
        check("interrupt not counted", out == "", out)
        # subagent streak keyed by agent_id
        D = {"file_path": "/nonexistent"}
        pre(D, "Read", **sub)
        fail(D, "Read", **sub)
        pre(D, "Read", **sub)
        code, out, _ = fail(D, "Read", **sub)
        check("subagent 2nd failure", context_of(out) == MSG_REPEAT_SUB)
        fr = rows(project, "tool-failures.tsv")
        check("subagent row has caller and type", fr[-1][1] == "ag1" and fr[-1][2] == "Explore" or fr[-1][2] == "", str(fr[-1]))
        # corrupt state file is tolerated
        with open(state_file, "w") as f:
            f.write("{broken")
        code, _, _ = pre({"command": "echo hi"})
        check("corrupt state tolerated", code == 0)
        # --- removed modes: agent-done / agent-notify are unknown now and write nothing ---
        code, out, _ = run("agent-notify", {"session_id": sid, "hook_event_name": "UserPromptSubmit", "prompt": "<task-notification><task-id>n1</task-id></task-notification>"}, project)
        check("agent-notify is an unknown mode: silent, writes nothing", code == 0 and out == "" and not os.path.exists(os.path.join(project, "logs", "dispatch.tsv")))
        code, out, _ = run("agent-done", ev("Agent", {"description": "d", "subagent_type": "Explore"}, tool_response={"status": "completed", "agentId": "a1", "totalTokens": 9}), project)
        check("agent-done is an unknown mode: silent, writes nothing", code == 0 and out == "" and not os.path.exists(os.path.join(project, "logs", "dispatch.tsv")))

        # md-guard decisions: a new unregistered md is blocked, a root doc is allowed
        code, _, err = run("md-guard", ev("Write", {"file_path": os.path.join(project, "BLOCKED.md")}, tool_use_id="blk1"), project)
        check("md-guard still blocks a new unregistered md", code == 2 and "md 가드" in err)
        code, _, _ = run("md-guard", ev("Write", {"file_path": os.path.join(project, "SPEC.md")}, tool_use_id="blk2"), project)
        check("md-guard still allows a root doc", code == 0)

        # --- selfcheck: are the harness plugins enabled for THIS project (fake config dir, fake project) ---
        config = tempfile.mkdtemp(prefix="hookconfig-")
        proj2 = tempfile.mkdtemp(prefix="hookproj-")
        try:
            real_settings = os.path.join(os.path.dirname(HOOK), "..", ".claude", "settings.json")
            os.makedirs(os.path.join(proj2, ".claude"))
            shutil.copyfile(real_settings, os.path.join(proj2, ".claude", "settings.json"))
            os.makedirs(os.path.join(config, "plugins"))
            records = os.path.join(config, "plugins", "installed_plugins.json")
            user_settings = os.path.join(config, "settings.json")
            proj_settings = os.path.join(proj2, ".claude", "settings.json")
            local_settings = os.path.join(proj2, ".claude", "settings.local.json")
            MSG_OPEN = ("하네스 경고: open-items 플러그인이 이 프로젝트 설정에서 켜져 있지 않습니다 — 진행 상태를 넘길 곳이 없습니다. "
                        "프로젝트 루트에서: claude plugin install open-items@borry-claude-harness --scope local (--plugin-dir로 시작했다면 설정에 흔적이 없으니 무시하세요)")

            def write_json(path, data):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f)

            def clear():
                for path in (user_settings, local_settings, records):
                    if os.path.exists(path):
                        os.remove(path)
                shutil.copyfile(real_settings, proj_settings)

            def self_check():
                code, out, err = run("selfcheck", {}, proj2, extra_env={"CLAUDE_CONFIG_DIR": config})
                return code, out.splitlines(), err

            def on(*names, market="borry-claude-harness", value=True):
                return {"enabledPlugins": {"%s@%s" % (n, market): value for n in names}}

            clear()
            code, lines, _ = self_check()
            check("selfcheck: nothing enabled warns for open-items", code == 0 and lines == [MSG_OPEN], str(lines))
            write_json(user_settings, on("open-items"))
            code, lines, _ = self_check()
            check("selfcheck: enabled at user level is silent", code == 0 and lines == [], str(lines))
            clear()
            write_json(local_settings, on("open-items"))
            code, lines, _ = self_check()
            check("selfcheck: open-items in settings.local.json is silent", code == 0 and lines == [], str(lines))
            clear()
            with open(proj_settings, encoding="utf-8") as f:
                proj = json.load(f)
            proj.update(on("open-items"))
            write_json(proj_settings, proj)
            code, lines, _ = self_check()
            check("selfcheck: open-items only in project settings.json counts", code == 0 and lines == [], str(lines))
            # the bug: an install record for some other project must not count as enabled here
            clear()
            write_json(records, {"version": 2, "plugins": {"open-items@borry-claude-harness": [{"scope": "local", "projectPath": "C:\\other\\project"}]}})
            code, lines, _ = self_check()
            check("selfcheck: installed elsewhere but off here warns", code == 0 and lines == [MSG_OPEN], str(lines))
            # explicit false: off, and the first file with an entry decides (local before project before user)
            clear()
            write_json(user_settings, on("open-items"))
            write_json(local_settings, on("open-items", value=False))
            code, lines, _ = self_check()
            check("selfcheck: false in settings.local.json beats true at user level", code == 0 and lines == [MSG_OPEN], str(lines))
            clear()
            write_json(user_settings, on("open-items", value=False))
            code, lines, _ = self_check()
            check("selfcheck: false at user level is off", code == 0 and lines == [MSG_OPEN], str(lines))
            write_json(local_settings, on("open-items"))
            code, lines, _ = self_check()
            check("selfcheck: true in settings.local.json beats false at user level", code == 0 and lines == [], str(lines))
            # the marketplace suffix does not matter
            clear()
            write_json(local_settings, on("open-items", market="some-fork"))
            code, lines, _ = self_check()
            check("selfcheck: another marketplace name still counts", code == 0 and lines == [], str(lines))
            write_json(local_settings, {"enabledPlugins": {"open-items-extra@borry-claude-harness": True, "xopen-items": True}})
            code, lines, _ = self_check()
            check("selfcheck: a different plugin name does not count", code == 0 and lines == [MSG_OPEN], str(lines))
            # broken or odd files fail open: no warning caused by them
            for label, path in (("user settings", user_settings), ("settings.local.json", local_settings), ("project settings.json", proj_settings)):
                clear()
                with open(path, "w", encoding="utf-8") as f:
                    f.write("{broken")
                code, lines, err = self_check()
                plugin_lines = [l for l in lines if "플러그인" in l]
                check("selfcheck: invalid JSON in %s gives no plugin warning" % label, code == 0 and plugin_lines == [] and "Traceback" not in err, str(lines) + err)
            clear()
            write_json(local_settings, ["not", "an", "object"])
            code, lines, _ = self_check()
            check("selfcheck: a non-object settings.local.json fails open", code == 0 and lines == [], str(lines))
            clear()
            write_json(user_settings, {"enabledPlugins": ["not", "a", "dict"]})
            code, lines, _ = self_check()
            check("selfcheck: odd enabledPlugins shape means not enabled", code == 0 and lines == [MSG_OPEN], str(lines))
            clear()
            with open(user_settings, "w", encoding="utf-8") as f:
                f.write("{broken")
            write_json(local_settings, on("open-items"))
            code, lines, _ = self_check()
            check("selfcheck: a broken user file does not hide an enabling local file", code == 0 and lines == [], str(lines))
            # the hook warning comes first, and plugin lines still appear when settings.json is gone
            clear()
            os.remove(proj_settings)
            code, lines, _ = self_check()
            check("selfcheck: hook warning first, plugin warnings after", code == 0 and len(lines) == 2 and lines[0].startswith("하네스 훅 경고") and lines[1:] == [MSG_OPEN], str(lines))
            # the agent deny rules: both present is silent, a missing one is one line naming that rule
            RULES = ("Agent(general-purpose)", "Agent(claude)")

            def deny_case(drop, whole_permissions=False):
                clear()
                write_json(user_settings, on("open-items"))
                data = load_json_file(proj_settings)
                if whole_permissions:
                    data.pop("permissions", None)
                else:
                    data["permissions"]["deny"] = [r for r in data["permissions"]["deny"] if r not in drop]
                write_json(proj_settings, data)
                return self_check()

            check("selfcheck: the real settings.json denies both agent rules", all(r in load_json_file(real_settings)["permissions"]["deny"] for r in RULES))
            code, lines, _ = deny_case(())
            check("selfcheck: both deny rules present is silent", code == 0 and lines == [], str(lines))
            for rule in RULES:
                code, lines, _ = deny_case((rule,))
                other = [r for r in RULES if r != rule][0]
                check("selfcheck: missing %s gives one line naming it" % rule,
                      code == 0 and len(lines) == 1 and lines[0].startswith("하네스 훅 경고") and rule in lines[0] and other not in lines[0], str(lines))
            code, lines, _ = deny_case(RULES)
            check("selfcheck: both deny rules missing give two lines", code == 0 and len(lines) == 2 and RULES[0] in lines[0] and RULES[1] in lines[1], str(lines))
            code, lines, _ = deny_case((), whole_permissions=True)
            check("selfcheck: no permissions block at all gives both lines", code == 0 and len(lines) == 2 and RULES[0] in lines[0] and RULES[1] in lines[1], str(lines))
            clear()
            write_json(user_settings, on("open-items"))
            data = load_json_file(proj_settings)
            data["permissions"]["deny"] = "not a list"
            write_json(proj_settings, data)
            code, lines, err = self_check()
            check("selfcheck: an odd deny shape means the rules are missing, without a traceback", code == 0 and len(lines) == 2 and "Traceback" not in err, str(lines) + err)
        finally:
            shutil.rmtree(config, ignore_errors=True)
            shutil.rmtree(proj2, ignore_errors=True)

        # --- HANDOFF.md note: selfcheck notices, the session-start note notice, subagents and handoff.py ---
        hconfig = tempfile.mkdtemp(prefix="hookconfig-")
        hproj = tempfile.mkdtemp(prefix="hookhand-")
        try:
            os.makedirs(os.path.join(hproj, ".claude"))
            shutil.copyfile(os.path.join(os.path.dirname(HOOK), "..", ".claude", "settings.json"), os.path.join(hproj, ".claude", "settings.json"))
            with open(os.path.join(hproj, ".claude", "settings.local.json"), "w", encoding="utf-8") as f:
                json.dump({"enabledPlugins": {"open-items@borry-claude-harness": True}}, f)
            note_path = os.path.join(hproj, "HANDOFF.md")
            WRITER = "9f0b4edb"
            BLANK_SENTENCE = "아직 인수인계가 없다. 쓰는 때와 양식은 `handoff-writing` 스킬에 있다."

            def put_note(written="", session="", base="", body=("- **어디까지 왔는가**: 기획 끝",), eol="\n", extra_lines=0, read=None):
                """The current layout (written / session / base); read=<text> gives the older layout with a read-date line instead of the base line."""
                if read is None:
                    cells = ["작성 시각:" + (" " + written if written else ""), "쓴 세션:" + (" " + session if session else ""), "기준 커밋:" + (" " + base if base else "")]
                else:
                    cells = ["작성 시각:" + (" " + written if written else ""), "읽은 시각:" + (" " + read if read else ""), "쓴 세션:" + (" " + session if session else "")]
                lines = ["# 세션 인수인계", ""] + cells + [""] + list(body) + ["- 줄"] * extra_lines
                with open(note_path, "wb") as f:
                    f.write((eol.join(lines) + eol).encode("utf-8"))

            def drop_note():
                if os.path.exists(note_path):
                    os.remove(note_path)

            def notes_of(event=None, raw=None):
                code, out, _ = run("selfcheck", {} if event is None else event, hproj, raw=raw, extra_env={"CLAUDE_CONFIG_DIR": hconfig})
                return code, out.splitlines()

            def start(source, session):
                event = {"hook_event_name": "SessionStart"}
                if source is not None:
                    event["source"] = source
                if session is not None:
                    event["session_id"] = session
                return event

            def raw_bytes():
                with open(note_path, "rb") as f:
                    return f.read()

            def note_line(commits, written="2026-11-26", session=WRITER):
                return ("하네스 안내: 인수인계 쪽지(HANDOFF.md)가 있습니다 — 작성 시각 %s, 쓴 세션 %s, %s. 본문은 싣지 않았습니다. "
                        "읽으려면 Read 도구로 HANDOFF.md를 열고 사용자 승인을 받습니다. 읽은 뒤에는 쓴 세션의 목록을 open_items의 adopt로 이어받을 수 있습니다." % (written, session, commits))

            NO_GIT = "그 뒤 커밋 수는 알 수 없습니다(git을 쓸 수 없거나 저장소가 아님)"
            NO_BASE = "그 뒤 커밋 수는 알 수 없습니다(쪽지의 기준 커밋이 이 브랜치에 없음(옛 양식, 브랜치 변경, 얕은 복제 포함))"

            def after(n):
                return "그 뒤 커밋 %d건(쪽지를 담은 커밋 포함)" % n

            MSG_H_UNSTAMPED = ("하네스 안내: HANDOFF.md에 본문이 있는데 작성 시각이 없습니다 — 사용자에게 알리세요. "
                               "방금 쓴 쪽지라면 python scripts/handoff.py written --session <목록 id> 를 실행합니다.")
            MSG_H_OLD = "하네스 안내: HANDOFF.md가 옛 형식입니다(작성 시각·쓴 세션 줄이 없음). 새 양식으로 바꾸는 방법은 README의 설치 절에 있습니다."

            def msg_h_long(n):
                return "하네스 안내: HANDOFF.md가 %d줄입니다(권장 24줄 안쪽). 다음 인수인계 때 통째로 고쳐 쓰고 지난 내용은 지우세요." % n

            # the hproj folder is no repository yet (a git folder above the temp dir must not count): commits are unknown
            drop_note()
            check("handoff selfcheck: no file is silent", notes_of() == (0, []), str(notes_of()))
            put_note(body=(BLANK_SENTENCE,))
            check("handoff selfcheck: blank form is silent", notes_of() == (0, []), str(notes_of()))
            put_note(written="2026-11-01", session=WRITER, base=("a" * 40), body=(BLANK_SENTENCE,))
            check("handoff selfcheck: reset body with cells is silent", notes_of() == (0, []), str(notes_of()))
            put_note(session=WRITER)
            check("handoff selfcheck: unstamped note", notes_of() == (0, [MSG_H_UNSTAMPED]), str(notes_of()))
            with open(note_path, "wb") as f:
                f.write("# 점검표\r\n\r\n- 하나\r\n".encode("utf-8"))
            check("handoff selfcheck: old format", notes_of() == (0, [MSG_H_OLD]), str(notes_of()))
            with open(note_path, "wb") as f:
                f.write("# 세션 인수인계\n\n작성 시각: 2026-11-26\n쓴 세션: 9f0b4edb\n\n- 본문\n".encode("utf-8"))
            check("handoff selfcheck: a header without the base line is old format", notes_of() == (0, [MSG_H_OLD]), str(notes_of()))

            # a note: one line, never the body, the file is never written
            for eol in ("\n", "\r\n"):
                put_note(written="2026-11-26", session=WRITER, base="a" * 40, eol=eol)
                before = raw_bytes()
                result = notes_of(start("startup", "a1b2c3d4-0000-1111"))
                check("handoff selfcheck: a note gives one line without the body (%r)" % eol, result == (0, [note_line(NO_GIT)]), str(result))
                check("handoff selfcheck: the note file is untouched (%r)" % eol, raw_bytes() == before)
                again = notes_of(start("startup", "ffff0000-aaaa"))
                check("handoff selfcheck: a second session gets the same line (%r)" % eol, again == result and raw_bytes() == before, str(again))
            put_note(written="2026-11-26 14:03:22", session=WRITER)
            check("handoff selfcheck: a written time with a clock is shown as it is",
                  notes_of(start("startup", "o")) == (0, [note_line(NO_GIT, written="2026-11-26 14:03:22")]))
            for source in ("compact", "resume"):
                put_note(written="2026-11-26", session=WRITER)
                result = notes_of(start(source, WRITER.upper() + "-1234-abcd"))
                check("handoff selfcheck: writing session + %s is silent" % source, result == (0, []), str(result))
            for source, session, label in (("clear", WRITER + "-1234", "writing session + clear"), ("startup", WRITER + "-1234", "writing session + startup"),
                                           (None, WRITER + "-1234", "writing session + no source"), ("compact", "other-1234", "another session + compact"),
                                           ("resume", "other-1234", "another session + resume"), ("startup", None, "no session_id")):
                put_note(written="2026-11-26", session=WRITER)
                result = notes_of(start(source, session))
                check("handoff selfcheck: note + %s gives the line" % label, result == (0, [note_line(NO_GIT)]), str(result))
            for label, event, raw in (("empty stdin", None, b""), ("broken JSON", None, b"{not json"), ("JSON that is not an object", None, b"[1, 2]"),
                                      ("empty object", {}, None), ("non-UTF-8 bytes", None, b"\xff\xfe\x00")):
                put_note(written="2026-11-26", session=WRITER)
                result = notes_of(event, raw=raw)
                check("handoff selfcheck: note + %s gives the line" % label, result == (0, [note_line(NO_GIT)]), str(result))
            # an older three-cell note (read-date line) is read the same way; the read date is ignored
            put_note(written="2026-11-26", session=WRITER, read="2026-11-27")
            before = raw_bytes()
            check("handoff selfcheck: an older three-cell note gives the line, the read date is ignored",
                  notes_of(start("startup", "o")) == (0, [note_line(NO_GIT)]) and raw_bytes() == before)
            # the read-date line makes no difference to the count: the stamp is not written by the hook any more
            put_note(written="2026-11-26", session=WRITER, extra_lines=24 - 7)
            result = notes_of(start("startup", "o"))
            check("handoff selfcheck: 24 lines is quiet about length", result == (0, [note_line(NO_GIT)]), str(result))
            put_note(written="2026-11-26", session=WRITER, extra_lines=25 - 7)
            result = notes_of(start("startup", "o"))
            check("handoff selfcheck: 25 lines adds the length line after the note line", result == (0, [note_line(NO_GIT), msg_h_long(25)]), str(result))
            put_note(body=(BLANK_SENTENCE,) + ("",) * 30)
            check("handoff selfcheck: length line even when the state is silent", notes_of() == (0, [msg_h_long(37)]), str(notes_of()))

            # commits since the note: counted from the base commit, from the written time for an older note, "unknown" otherwise
            def git_h(*args):
                p = subprocess.run(["git", "-C", hproj, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"] + list(args),
                                   capture_output=True, encoding="utf-8", errors="replace")
                return p.stdout.strip()

            git_h("init", "-q")
            put_note(written="2026-11-26", session=WRITER, base="a" * 40)
            check("handoff selfcheck: a repository without commits gives unknown", notes_of(start("startup", "o")) == (0, [note_line(NO_GIT)]))
            for k in range(4):
                git_h("commit", "-q", "--allow-empty", "-m", "c%d" % k)
            put_note(written="2026-11-26", session=WRITER, base=git_h("rev-parse", "HEAD~2"))
            before = raw_bytes()
            check("handoff selfcheck: commits after the base are counted", notes_of(start("startup", "o")) == (0, [note_line(after(2))]))
            check("handoff selfcheck: counting leaves the file alone", raw_bytes() == before)
            put_note(written="2026-11-26", session=WRITER, base=git_h("rev-parse", "HEAD"))
            check("handoff selfcheck: no commit after the base gives 0", notes_of(start("startup", "o")) == (0, [note_line(after(0))]))
            put_note(written="2026-11-26", session=WRITER, base="b" * 40)
            check("handoff selfcheck: a base that is not in the repository gives unknown", notes_of(start("startup", "o")) == (0, [note_line(NO_BASE)]))
            put_note(written="2026-11-26", session=WRITER, base="not-a-hash")
            check("handoff selfcheck: a base that is not a hash gives unknown", notes_of(start("startup", "o")) == (0, [note_line(NO_BASE)]))
            put_note(written="2000-01-01", session=WRITER)
            check("handoff selfcheck: no base falls back to the written time", notes_of(start("startup", "o")) == (0, [note_line(after(4), written="2000-01-01")]))
            put_note(written="2000-01-01", session=WRITER, read="2000-01-02")
            check("handoff selfcheck: an older note counts from its written time", notes_of(start("startup", "o")) == (0, [note_line(after(4), written="2000-01-01")]))
            put_note(written="2026-11-26", session=WRITER, base=git_h("rev-parse", "HEAD~1"), extra_lines=25 - 7)
            check("handoff selfcheck: count line then length line",
                  notes_of(start("startup", "o")) == (0, [note_line(after(1)), msg_h_long(25)]))
            put_note(written="2026-11-26", session=WRITER, base=git_h("rev-parse", "HEAD~1"))
            # git cannot be started: the note line still comes, with "unknown"
            code, out, _ = run("selfcheck", start("startup", "o"), hproj, extra_env={"CLAUDE_CONFIG_DIR": hconfig, "PATH": hconfig})
            check("handoff selfcheck: without git the note line says unknown", code == 0 and out.splitlines() == [note_line(NO_GIT)], out)

            # no gate: a note stops no edit and no agent call
            def gate(mode, tool, inp):
                event = ev(tool, inp)
                event["session_id"] = sid
                return run(mode, event, hproj)

            target = os.path.join(hproj, "SPEC.md")
            put_note(written="2026-11-26", session=WRITER)
            before = raw_bytes()
            for mode, tool, inp in (("md-guard", "Write", {"file_path": target}), ("md-guard", "Edit", {"file_path": target, "old_string": "a", "new_string": "b"}),
                                    ("dispatch-check", "Agent", {"prompt": "just research", "description": "r", "subagent_type": "Explore"}),
                                    ("md-guard", "NotebookEdit", {"notebook_path": os.path.join(hproj, "n.ipynb")})):
                code, _, err = gate(mode, tool, inp)
                check("no handoff gate: %s passes with a note" % tool, code == 0, err)
            check("no handoff gate: nothing is logged as handoff-unread", "handoff-unread" not in [r[5] for r in rows(hproj, "guard-blocks.tsv")])
            check("no handoff gate: the note is untouched", raw_bytes() == before)

            # fail open: the hook cannot load handoff.py -> selfcheck is silent about the note
            alone = tempfile.mkdtemp(prefix="hookalone-")
            try:
                lone_hook = os.path.join(alone, "harness-hook.py")
                shutil.copyfile(HOOK, lone_hook)
                p = subprocess.run([sys.executable, lone_hook, "selfcheck"], capture_output=True, input=b"",
                                   env=dict(os.environ, CLAUDE_PROJECT_DIR=hproj, CLAUDE_CONFIG_DIR=hconfig), cwd=hproj)
                check("handoff selfcheck is silent when handoff.py cannot be loaded", p.returncode == 0 and "인수인계 쪽지".encode("utf-8") not in p.stdout
                      and b"Traceback" not in p.stderr, p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace"))
                check("handoff selfcheck without handoff.py leaves the note alone", raw_bytes() == before)
                # an older handoff.py without commits_since next to this hook: the note line stays, the count is unknown
                with open(os.path.join(os.path.dirname(HOOK), "handoff.py"), encoding="utf-8") as f:
                    older = f.read().replace("def commits_since(", "def counted_since(")
                with open(os.path.join(alone, "handoff.py"), "w", encoding="utf-8", newline="\n") as f:
                    f.write(older)
                p = subprocess.run([sys.executable, lone_hook, "selfcheck"], capture_output=True, input=b"",
                                   env=dict(os.environ, CLAUDE_PROJECT_DIR=hproj, CLAUDE_CONFIG_DIR=hconfig), cwd=hproj)
                check("handoff selfcheck: a handoff.py without commits_since still gives the note line, count unknown",
                      p.returncode == 0 and p.stdout.decode("utf-8").splitlines() == [note_line(NO_GIT)] and b"Traceback" not in p.stderr,
                      p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace"))
            finally:
                shutil.rmtree(alone, ignore_errors=True)

            # running scripts/handoff.py: the PM may (clear asks, see below), a subagent may not (the note is a PM document); reading the script is fine
            for command in ("python scripts/handoff.py clear", "python scripts/handoff.py status", "py scripts/handoff.py written --session 9f0b4edb",
                            "python3 ./scripts/handoff.py clear --file HANDOFF.md", "cd scripts && python handoff.py status",
                            "bash -c 'python scripts/handoff.py clear'", "python scripts\\handoff.py status"):
                code, _, err = run("guard", ev("Bash", {"command": command}, agent_id="ag9", agent_type="general-purpose"), hproj)
                check("subagent running handoff.py blocked: %s" % command, code == 2 and MSG_PMDOC in err.replace("\r\n", "\n"), err)
                code, _, err = run("guard", ev("Bash", {"command": command}), hproj)
                check("main running handoff.py is not blocked: %s" % command, code == 0, err)
            check("handoff.py run by a subagent is logged as pm-doc", "pm-doc" in [r[5] for r in rows(hproj, "guard-blocks.tsv")])
            for command in ("cat scripts/handoff.py", "python scripts/test-handoff.py", "git diff --stat scripts/handoff.py", "wc -l scripts/handoff.py"):
                code, _, err = run("guard", ev("Bash", {"command": command}, agent_id="ag9", agent_type="general-purpose"), hproj)
                check("subagent may still work on the script: %s" % command, code == 0, err)
            code, _, _ = run("guard", ev("Read", {"file_path": os.path.join(hproj, "scripts", "handoff.py")}, agent_id="ag9", agent_type="general-purpose"), hproj)
            check("subagent may Read scripts/handoff.py", code == 0)
            # the instruction-document scripting rule must not catch the PM's handoff.py calls
            code, out, err = run("guard", ev("Bash", {"command": "python scripts/handoff.py written --session 9f0b4edb --file HANDOFF.md"}), hproj)
            check("protected-write rule does not catch handoff.py, and naming the file is no approval request", code == 0 and MSG_PROTECTED not in err and out == "", out + err)

            # --- the PM showing the content of HANDOFF.md, or emptying it, is asked (permissionDecision ask), never blocked ---
            ASK_REASON = ("이 호출은 HANDOFF.md(인수인계 쪽지)의 내용을 보여 줍니다. 쪽지는 사용자가 읽기를 승인한 세션만 읽습니다. "
                          "승인 창이 없는 실행(-p)에서는 거부됩니다. 읽을지는 사용자가 정합니다.")
            CLEAR_REASON = ("이 호출은 HANDOFF.md(인수인계 쪽지)의 본문을 비웁니다. 승인 창이 없는 실행(-p)에서는 거부됩니다. 비울지는 사용자가 정합니다.")

            def asked(tool, inp, reason=ASK_REASON, **extra):
                """(is an ask with exactly this reason, the raw output)."""
                code, out, err = run("guard", ev(tool, inp, **extra), hproj)
                try:
                    out_data = json.loads(out)["hookSpecificOutput"]
                except (ValueError, KeyError):
                    return False, out + err
                good = (code == 0 and err == "" and out.isascii() and set(out_data) == {"hookEventName", "permissionDecision", "permissionDecisionReason"}
                        and out_data["hookEventName"] == "PreToolUse" and out_data["permissionDecision"] == "ask" and out_data["permissionDecisionReason"] == reason)
                return good, out + err

            def not_asked(tool, inp, **extra):
                code, out, err = run("guard", ev(tool, inp, **extra), hproj)
                return code == 0 and out == "", out + err

            for tool, inp in (("Read", {"file_path": "HANDOFF.md"}), ("Read", {"file_path": os.path.join(hproj, "HANDOFF.md")}),
                              ("Read", {"file_path": "C:\\p\\handoff.md"}), ("Grep", {"pattern": "x", "path": "HANDOFF.md"}),
                              ("Grep", {"pattern": "x", "path": hproj, "glob": "HANDOFF.md"}),
                              ("Bash", {"command": "cat HANDOFF.md"}), ("Bash", {"command": "head -20 ./HANDOFF.md"}), ("Bash", {"command": "grep -n x HANDOFF.md"}),
                              ("Bash", {"command": "git show HEAD:HANDOFF.md"}), ("Bash", {"command": "git diff HANDOFF.md"}),
                              ("Bash", {"command": "od -c HANDOFF.md"}), ("Bash", {"command": "xxd HANDOFF.md"}),
                              ("PowerShell", {"command": "Get-Content HANDOFF.md"}), ("PowerShell", {"command": "gc ./HANDOFF.md"}),
                              ("PowerShell", {"command": "type HANDOFF.md"}), ("PowerShell", {"command": "Select-String x HANDOFF.md"}),
                              ("PowerShell", {"command": "cat HANDOFF.md | Select-Object -First 5"})):
                ok, detail = asked(tool, inp)
                check("main %s asks: %s" % (tool, json.dumps(inp, ensure_ascii=False)[:60]), ok, detail)
            for command in ("python - <<'EOF'\nprint(open('HANDOFF.md').read())\nEOF", "powershell -Command \"Get-Content HANDOFF.md\""):
                code, out, err = run("guard", ev("Bash", {"command": command}), hproj)  # an inline interpreter naming the file is the older protected-write block
                check("main inline interpreter naming HANDOFF.md stays blocked: %s" % command[:30].replace("\n", " "), code == 2 and MSG_PROTECTED in err, out + err)
            for tool, inp in (("Bash", {"command": "wc -l HANDOFF.md"}), ("Bash", {"command": "ls HANDOFF.md"}), ("Bash", {"command": "git add HANDOFF.md"}),
                              ("Bash", {"command": "git log --oneline -- HANDOFF.md"}), ("Bash", {"command": "grep -c x HANDOFF.md"}),
                              ("Bash", {"command": "python scripts/handoff.py status"}), ("Bash", {"command": "python scripts/handoff.py written --file HANDOFF.md --session 9f0b4edb"}),
                              ("Bash", {"command": "cat CLAUDE.md"}), ("Glob", {"pattern": "**/HANDOFF.md"}), ("Read", {"file_path": "README.md"}),
                              ("Grep", {"pattern": "HANDOFF", "path": "README.md"}), ("PowerShell", {"command": "Get-Content CLAUDE.md"}),
                              ("PowerShell", {"command": "python scripts/handoff.py status"}), ("PowerShell", {"command": "Get-ChildItem"})):
                ok, detail = not_asked(tool, inp)
                check("main %s passes without a question: %s" % (tool, json.dumps(inp, ensure_ascii=False)[:60]), ok, detail)
            for tool, inp in (("Bash", {"command": "python scripts/handoff.py clear"}), ("Bash", {"command": "py scripts/handoff.py clear --file HANDOFF.md"}),
                              ("Bash", {"command": "python3 ./scripts/handoff.py status && python scripts/handoff.py clear"}),
                              ("Bash", {"command": "bash -c 'python scripts/handoff.py clear'"}), ("Bash", {"command": "python scripts\\handoff.py CLEAR"}),
                              ("PowerShell", {"command": "python scripts/handoff.py clear"}), ("PowerShell", {"command": "py scripts\\handoff.py clear"})):
                ok, detail = asked(tool, inp, reason=CLEAR_REASON)
                check("main %s asks before clear: %s" % (tool, json.dumps(inp, ensure_ascii=False)[:60]), ok, detail)
            for tool, inp in (("Bash", {"command": "python scripts/handoff.py clear"}), ("PowerShell", {"command": "python scripts/handoff.py clear"}),
                              ("Read", {"file_path": "HANDOFF.md"}), ("Bash", {"command": "cat HANDOFF.md"}), ("PowerShell", {"command": "Get-Content HANDOFF.md"})):
                code, out, err = run("guard", ev(tool, inp, agent_id="ag9", agent_type="general-purpose"), hproj)
                check("subagent %s is blocked, not asked: %s" % (tool, json.dumps(inp, ensure_ascii=False)[:50]),
                      code == 2 and out == "" and MSG_PMDOC in err.replace("\r\n", "\n"), out + err)
            logged = rows(hproj, "guard-blocks.tsv")
            check("asks are logged with their rule ids", {"handoff-ask", "handoff-clear-ask"} <= {r[5] for r in logged}
                  and any(r[5] == "handoff-clear-ask" and r[2] == "pm" and r[4] == "PowerShell" and r[6] == "python scripts/handoff.py clear" for r in logged)
                  and any(r[5] == "handoff-ask" and r[2] == "pm" and r[4] == "PowerShell" and r[6] == "Get-Content HANDOFF.md" for r in logged), str(logged[-4:]))
            # without the message file the question still comes, with the short notice as the reason
            os.remove(os.path.join(hproj, MESSAGES_REL))
            code, out, err = run("guard", ev("Read", {"file_path": "HANDOFF.md"}), hproj, messages=False)
            try:
                data = json.loads(out)["hookSpecificOutput"]
            except (ValueError, KeyError):
                data = {}
            check("without the message file the question still comes, with the short notice",
                  code == 0 and data.get("permissionDecision") == "ask" and data.get("permissionDecisionReason", "").startswith("하네스 안내(문구 파일")
                  and "handoff-ask" in data.get("permissionDecisionReason", ""), out + err)
            put_messages(hproj)

            # --- INCIDENTS queue: selfcheck notice, subagent write block, document allow-list ---
            iproj = tempfile.mkdtemp(prefix="hookinc-")
            try:
                os.makedirs(os.path.join(iproj, ".claude"))
                os.makedirs(os.path.join(iproj, "scripts"))
                put_messages(iproj)
                shutil.copyfile(os.path.join(os.path.dirname(HOOK), "..", ".claude", "settings.json"), os.path.join(iproj, ".claude", "settings.json"))
                with open(os.path.join(iproj, ".claude", "settings.local.json"), "w", encoding="utf-8") as f:
                    json.dump({"enabledPlugins": {"open-items@borry-claude-harness": True}}, f)
                ihook = os.path.join(iproj, "scripts", "harness-hook.py")
                shutil.copyfile(HOOK, ihook)
                inc_path = os.path.join(iproj, "INCIDENTS.md")
                fake_path = os.path.join(iproj, "scripts", "incidents.py")
                FAKE_OK = (
                    "import re\n"
                    "def open_entries(path):\n"
                    "    try:\n"
                    "        text = open(path, encoding='utf-8').read()\n"
                    "    except OSError:\n"
                    "        return []\n"
                    "    out = []\n"
                    "    for line in text.splitlines():\n"
                    "        m = re.match(r'^## #(\\d+) (.+) \\((\\d{4}-\\d{2}-\\d{2})\\) — (\\d+)회$', line)\n"
                    "        if m:\n"
                    "            out.append((int(m.group(1)), m.group(2), int(m.group(4))))\n"
                    "            continue\n"
                    "        m = re.match(r'^## #(\\d+)\\b\\s*(.*)$', line)\n"
                    "        if m:\n"
                    "            out.append((int(m.group(1)), m.group(2), None))\n"
                    "    return out\n")

                def put_fake(source=FAKE_OK):
                    with open(fake_path, "w", encoding="utf-8", newline="\n") as f:
                        f.write(source)

                def put_inc(entries, old=0, eol="\n"):
                    lines = ["# 사고 대기열", "", "다음 번호: 99", ""]
                    for num, title, count in entries:
                        lines += ["## #%d %s (2026-11-20) — %d회" % (num, title, count), "", "- 사고: x", ""]
                    for k in range(old):
                        lines += ["## #%d 옛 항목 %d (2026-10-01) — 해결됨" % (50 + k, k), "", "- 사고: y", ""]
                    with open(inc_path, "wb") as f:
                        f.write(eol.join(lines).encode("utf-8"))

                def inc_out(hook=ihook, cwd=iproj, event=None):
                    p = subprocess.run([sys.executable, hook, "selfcheck"], capture_output=True, input=json.dumps(event or {}).encode("utf-8"),
                                       env=dict(os.environ, CLAUDE_PROJECT_DIR=cwd, CLAUDE_CONFIG_DIR=hconfig), cwd=cwd)
                    return p.returncode, p.stdout.decode("utf-8").splitlines(), p.stderr.decode("utf-8")

                HEAD_I = "하네스 안내: 아직 장치로 옮기지 못한 사고가 %d건 있습니다%s. 전문: python scripts/incidents.py list --full"
                AGAIN_I = "(2회 이상 %d건은 옮길 차례)"
                put_inc([(1, "하나", 1)])
                code, lines, err = inc_out()
                check("incidents selfcheck: no incidents.py is silent", code == 0 and lines == [] and "Traceback" not in err, str((lines, err)))
                put_fake()
                os.remove(inc_path)
                check("incidents selfcheck: no INCIDENTS.md is silent", inc_out()[1] == [])
                put_inc([])
                check("incidents selfcheck: zero open entries is silent", inc_out()[1] == [])
                put_inc([(1, "하나", 1)])
                code, lines, err = inc_out()
                check("incidents selfcheck: one entry", code == 0 and lines == [HEAD_I % (1, ""), "#1 하나 — 1회"], str(lines))
                put_inc([(3, "셋", 1), (4, "넷", 2), (2, "둘", 1)])
                code, lines, err = inc_out()
                check("incidents selfcheck: three entries, one twice, sorted by count then number",
                      lines == [HEAD_I % (3, AGAIN_I % 1), "#4 넷 — 2회", "#2 둘 — 1회", "#3 셋 — 1회"], str(lines))
                put_inc([(1, "가", 2), (2, "나", 3), (3, "다", 1), (4, "라", 3)], eol="\r\n")
                check("incidents selfcheck: CRLF file, several repeated",
                      inc_out()[1] == [HEAD_I % (4, AGAIN_I % 3), "#2 나 — 3회", "#4 라 — 3회", "#1 가 — 2회", "#3 다 — 1회"], str(inc_out()[1]))
                put_inc([(n_, "제목%d" % n_, 1) for n_ in range(1, 9)])
                lines = inc_out()[1]
                check("incidents selfcheck: eight entries show all, no more line", len(lines) == 9 and lines[-1] == "#8 제목8 — 1회", str(lines))
                put_inc([(n_, "제목%d" % n_, 1) for n_ in range(1, 10)])
                lines = inc_out()[1]
                check("incidents selfcheck: nine entries show eight and a more line",
                      len(lines) == 10 and lines[0] == HEAD_I % (9, "") and lines[8] == "#8 제목8 — 1회" and lines[9] == "… 외 1건", str(lines))
                put_inc([(n_, "제목%d" % n_, 1) for n_ in range(1, 13)])
                lines = inc_out()[1]
                check("incidents selfcheck: twelve entries stay within ten lines", len(lines) == 10 and lines[9] == "… 외 4건", str(lines))
                put_inc([(1, "하나", 1)], old=2)
                check("incidents selfcheck: old-format entries are not counted and get their own line",
                      inc_out()[1] == [HEAD_I % (1, ""), "#1 하나 — 1회", "하네스 안내: INCIDENTS.md에 옛 양식 항목이 2건 있습니다. close로 지우세요."], str(inc_out()[1]))
                put_inc([], old=1)
                check("incidents selfcheck: only an old-format entry gives only the old line",
                      inc_out()[1] == ["하네스 안내: INCIDENTS.md에 옛 양식 항목이 1건 있습니다. close로 지우세요."], str(inc_out()[1]))
                put_inc([(1, "하나", 1)])
                put_fake("def open_entries(path):\n    raise RuntimeError('boom')\n")
                code, lines, err = inc_out()
                check("incidents selfcheck: a raising open_entries is silent", code == 0 and lines == [] and "Traceback" not in err, str((lines, err)))
                put_fake("x = 1\n")
                code, lines, err = inc_out()
                check("incidents selfcheck: a missing open_entries is silent", code == 0 and lines == [] and "Traceback" not in err, str((lines, err)))
                put_fake("def open_entries(:\n")
                code, lines, err = inc_out()
                check("incidents selfcheck: a broken incidents.py is silent", code == 0 and lines == [] and "Traceback" not in err, str((lines, err)))
                put_fake("def open_entries(path):\n    return 5\n")
                check("incidents selfcheck: a wrong return value is silent", inc_out()[1] == [])
                put_fake()
                # order: hook warning, handoff note, then incidents
                os.remove(os.path.join(iproj, ".claude", "settings.json"))
                shutil.copyfile(os.path.join(os.path.dirname(HOOK), "handoff.py"), os.path.join(iproj, "scripts", "handoff.py"))
                with open(os.path.join(iproj, "HANDOFF.md"), "wb") as f:
                    f.write("# 점검표\r\n\r\n- 하나\r\n".encode("utf-8"))
                put_inc([(1, "하나", 2)])
                lines = inc_out()[1]
                check("incidents selfcheck: comes after the hook warning and the handoff notice",
                      len(lines) == 4 and lines[0].startswith("하네스 훅 경고") and lines[1] == MSG_H_OLD and lines[2] == HEAD_I % (1, AGAIN_I % 1)
                      and lines[3] == "#1 하나 — 2회", str(lines))
                shutil.copyfile(os.path.join(os.path.dirname(HOOK), "..", ".claude", "settings.json"), os.path.join(iproj, ".claude", "settings.json"))
                os.remove(os.path.join(iproj, "HANDOFF.md"))
                os.remove(os.path.join(iproj, "scripts", "handoff.py"))
                check("incidents selfcheck: works without handoff.py", inc_out()[1] == [HEAD_I % (1, AGAIN_I % 1), "#1 하나 — 2회"], str(inc_out()[1]))

                # subagent writes to the queue are blocked, list passes, the PM may do anything
                SUB = dict(agent_id="ag9", agent_type="general-purpose")
                MSG_INCW = "사고 기록은 PM만 고칩니다 — 필요한 내용은 보고에 적어 PM에게 요청하세요"
                abs_script = os.path.join(iproj, "scripts", "incidents.py")
                writes = ["python scripts/incidents.py add --title x", "python scripts/incidents.py again 3", "python scripts/incidents.py close 3",
                          "python3 ./scripts/incidents.py close 1", "py scripts/incidents.py again 2", "python scripts\\incidents.py add",
                          "python .\\scripts\\incidents.py close 2", "python %s close 3" % abs_script, "cd scripts && python incidents.py add",
                          "git status && python scripts/incidents.py close 4", "echo hi; python scripts/incidents.py again 1 && echo done",
                          "bash -c 'python scripts/incidents.py close 3'", "python -u scripts/incidents.py add", "python scripts/incidents.py"]
                for command in writes:
                    code, _, err = run("guard", ev("Bash", {"command": command}, **SUB), iproj)
                    check("subagent running incidents.py write blocked: %s" % command, code == 2 and MSG_INCW in err.replace("\r\n", "\n"), err)
                    code, _, err = run("guard", ev("Bash", {"command": command}), iproj)
                    check("main running incidents.py passes: %s" % command, code == 0, err)
                check("incidents.py write by a subagent is logged as incidents-write", "incidents-write" in [r[5] for r in rows(iproj, "guard-blocks.tsv")])
                for command in ("python scripts/incidents.py list", "python scripts/incidents.py list --full", "py ./scripts/incidents.py list --full",
                                "python scripts\\incidents.py list --full", "python %s list --full" % abs_script, "cd scripts && python incidents.py list",
                                "python3 scripts/incidents.py list --full && git log --oneline -5", "cat scripts/incidents.py", "python scripts/test-incidents.py",
                                "git diff --stat scripts/incidents.py", "wc -l scripts/incidents.py", "grep -n close scripts/incidents.py"):
                    code, _, err = run("guard", ev("Bash", {"command": command}, **SUB), iproj)
                    check("subagent may still read the queue by script: %s" % command, code == 0, err)
                code, _, err = run("guard", ev("Bash", {"command": "cat INCIDENTS.md"}, **SUB), iproj)
                check("subagent cat INCIDENTS.md is still blocked", code == 2 and MSG_RUNLOG in err, err)
                code, _, err = run("guard", ev("Bash", {"command": "cat INCIDENTS.md"}), iproj)
                check("main cat INCIDENTS.md is blocked (incidents-direct)", code == 2 and MSG_INCDIRECT in err, err)
                code, _, err = run("guard", ev("Read", {"file_path": os.path.join(iproj, "INCIDENTS.md")}, **SUB), iproj)
                check("subagent Read INCIDENTS.md is still blocked", code == 2 and MSG_RUNLOG in err, err)

                # document allow-list
                code, _, err = run("md-guard", ev("Write", {"file_path": os.path.join(iproj, "INCIDENTS_SUMMARY.md")}), iproj)
                check("md-guard allows a new INCIDENTS_SUMMARY.md at the root", code == 0, err)
                code, _, err = run("md-guard", ev("Write", {"file_path": os.path.join(iproj, "sub", "INCIDENTS_SUMMARY.md")}), iproj)
                check("md-guard still stops INCIDENTS_SUMMARY.md below the root", code == 2 and "md 가드" in err, err)
                for tool, inp in (("Read", {"file_path": os.path.join(iproj, "INCIDENTS_SUMMARY.md")}), ("Bash", {"command": "cat INCIDENTS_SUMMARY.md"}),
                                  ("Grep", {"pattern": "x", "path": os.path.join(iproj, "INCIDENTS_SUMMARY.md")})):
                    code, _, err = run("guard", ev(tool, inp, **SUB), iproj)
                    check("subagent %s of INCIDENTS_SUMMARY.md passes" % tool, code == 0, err)
                open(os.path.join(iproj, "INCIDENTS_SUMMARY.md"), "w").close()
                code, _, err = run("md-guard", ev("Write", {"file_path": os.path.join(iproj, "NOTES.md")}), iproj)
                role = [r for r in err.splitlines() if "INCIDENTS" in r]
                check("md-guard lists the new role texts", any("장치로 옮기지 못한 실수의 대기열" in r for r in role) and any("사고 정리 표 — 검토 때마다 덮어씀" in r for r in role), err)
            finally:
                shutil.rmtree(iproj, ignore_errors=True)
        finally:
            shutil.rmtree(hconfig, ignore_errors=True)
            shutil.rmtree(hproj, ignore_errors=True)

        # --- .claude/hook-messages.md: lookup, default text, description lines, line endings, protection, selfcheck, lint ---
        def default_block(name):
            return '하네스 훅이 막았습니다(문구 파일 .claude/hook-messages.md에서 "%s"을 찾지 못했습니다).' % name

        def default_notice(name):
            return '하네스 안내(문구 파일 .claude/hook-messages.md에서 "%s"을 찾지 못했습니다).' % name

        mproj = tempfile.mkdtemp(prefix="hookmsg-")
        mconfig = tempfile.mkdtemp(prefix="hookmsgcfg-")
        rsids = []
        SUBAG = {"agent_id": "ag1", "agent_type": "Explore"}
        try:
            msg_path = os.path.join(mproj, MESSAGES_REL)

            def put_text(text, eol="\n"):
                os.makedirs(os.path.dirname(msg_path), exist_ok=True)
                with open(msg_path, "wb") as f:
                    f.write(text.replace("\n", eol).encode("utf-8"))

            def drop_messages():
                if os.path.exists(msg_path):
                    os.remove(msg_path)

            def md_stop(messages=True):
                code, _, err = run("md-guard", ev("Write", {"file_path": os.path.join(mproj, "NOTES.md")}), mproj, messages=messages)
                return code, err.replace("\r\n", "\n")

            # (가) a missing file, a missing name and a failing fill keep the verdict and give the short default text
            drop_messages()
            check("messages: no file, md-guard still blocks with the default text", md_stop(False) == (2, default_block("doc-guard") + "\n"), str(md_stop(False)))
            code, _, err = run("dispatch-check", ev("Agent", {"prompt": "[구현 디스패치]\n## 역할"}), mproj, messages=False)
            check("messages: no file, dispatch-check still blocks with the default text", code == 2 and err.replace("\r\n", "\n") == default_block("dispatch-missing") + "\n", err)
            for label, tool, inp, extra, name in (
                    ("incidents", "Read", {"file_path": "INCIDENTS.md"}, SUBAG, "incidents"),
                    ("old-log", "Read", {"file_path": "RUN_LOG.md"}, {}, "old-log"),
                    ("incidents-direct", "Read", {"file_path": "INCIDENTS.md"}, {}, "incidents-direct"),
                    ("pm-doc", "Read", {"file_path": "HANDOFF.md"}, SUBAG, "pm-doc"),
                    ("incidents-write", "Bash", {"command": "python scripts/incidents.py close 3"}, SUBAG, "incidents-write"),
                    ("protected-write", "Bash", {"command": "echo hi > CLAUDE.md"}, {}, "protected-write")):
                code, _, err = run("guard", ev(tool, inp, **extra), mproj, messages=False)
                check("messages: no file, guard %s still blocks with the default text" % label,
                      code == 2 and err.replace("\r\n", "\n") == default_block(name) + "\n", err)
            check("messages: the block rows are still logged without the file",
                  {"incidents", "incidents-direct", "old-log", "pm-doc", "incidents-write", "protected-write"} <= {r[5] for r in rows(mproj, "guard-blocks.tsv")})
            for who, extra, name in (("main", {}, "repeat-main"), ("sub", {"agent_id": "ag9", "agent_type": "Explore"}, "repeat-sub")):
                rsid = "m-" + uuid.uuid4().hex
                rsids.append(rsid)
                call = {"command": "ls /no-such-dir-zz"}
                for k in (1, 2):
                    code, out, _ = run("tool-failure", ev("Bash", call, session_id=rsid, error="x", **extra), mproj, messages=False)
                check("messages: no file, the repeat notice is the short notice (%s)" % who, code == 0 and context_of(out) == default_notice(name), out)
                code, _, err = run("guard", ev("Bash", call, session_id=rsid, **extra), mproj, messages=False)
                check("messages: no file, the third identical call is still blocked (%s)" % who, code == 2 and err.replace("\r\n", "\n") == default_block(name) + "\n", err)
            put_text("# 훅 문구\n\n## other\n> 다른 것\n\nx\n")
            check("messages: a missing name gives the default text", md_stop() == (2, default_block("doc-guard") + "\n"), str(md_stop()))
            for broken in ("{nope} {rel}", "{} {rel}", "{0}", "열린 { 중괄호 {rel}", "{rel.x}", "{rel[3]}x{allowlist!z}"):
                put_text("## doc-guard\n> 설명\n\n" + broken + "\n")
                check("messages: a fill that fails gives the default text and the verdict stays (%s)" % broken, md_stop() == (2, default_block("doc-guard") + "\n"), str(md_stop()))
            put_text("## doc-guard\n> 설명\n")
            check("messages: an empty body still blocks", md_stop()[0] == 2, str(md_stop()))
            put_text("## incidents\n> 설명\n\n{x} 중괄호\n")
            code, _, err = run("guard", ev("Read", {"file_path": "INCIDENTS.md"}, **SUBAG), mproj)
            check("messages: a message called without blanks is not filled (braces stay as written)", code == 2 and err.replace("\r\n", "\n") == "{x} 중괄호\n", err)

            # (나) the description line never reaches the model; blank lines around the body go, inner lines stay as written
            body = "md 가드: {rel}\n  들여쓴 줄\n\n세 번째 {allowlist}"
            text = "# 훅 문구\n\n설명 문단\n\n## doc-guard\n> 이 설명은 모델에게 가지 않는다\n\n\n" + body + "\n\n\n## next\n> 다음\n\n다음 본문\n"
            put_text(text)
            LF_OUT = md_stop()
            check("messages: description line is dropped, header and next section are not included",
                  LF_OUT == (2, "md 가드: NOTES.md\n  들여쓴 줄\n\n세 번째 .claude/md-allowlist.txt\n"), str(LF_OUT))
            # (다) CRLF and LF files read the same
            put_text(text, eol="\r\n")
            crlf = md_stop()
            check("messages: a CRLF file gives the same text as an LF file", crlf == LF_OUT and "\r" not in crlf[1], str(crlf))
            with open(msg_path, "wb") as f:
                f.write("## doc-guard\n> 설명\n\n본문 {rel}".encode("utf-8"))
            check("messages: a file without a final newline reads", md_stop() == (2, "본문 NOTES.md\n"), str(md_stop()))
            with open(MESSAGES_SRC, encoding="utf-8", newline="") as f:
                real_text = f.read().replace("\r\n", "\n")
            descriptions = [l[2:].strip() for l in real_text.split("\n") if l.startswith("> ")]
            shutil.copyfile(MESSAGES_SRC, msg_path)
            real = md_stop()
            check("messages: the real doc-guard text carries no description line", real[0] == 2 and bool(descriptions) and not any(d in real[1] for d in descriptions), str(real))
            check("messages: the real file has a description under every section",
                  len(descriptions) == len(re.findall(r"^## ", real_text, re.M)) and len(descriptions) > 10, str(len(descriptions)))

            # (라) a shell may not rewrite the file; reading it is fine
            for command in ("echo x > .claude/hook-messages.md", "sed -i 's/a/b/' .claude/hook-messages.md", "cp /tmp/x .claude/hook-messages.md",
                            "python -c \"open('.claude/hook-messages.md','w').write('x')\"", "echo x | tee -a .claude/hook-messages.md",
                            "mv /tmp/x .claude/hook-messages.md", "python - <<'EOF'\nopen('.claude/hook-messages.md','w')\nEOF"):
                code, _, err = run("guard", ev("Bash", {"command": command}), mproj)
                check("messages: shell write blocked: %s" % command.splitlines()[0], code == 2 and "지시 문서는 셸이나 스크립트로" in err, err)
            for command in ("cat .claude/hook-messages.md", "grep -n doc-guard .claude/hook-messages.md", "git diff .claude/hook-messages.md",
                            "git add .claude/hook-messages.md", "git commit -m 'edit .claude/hook-messages.md'", "wc -l .claude/hook-messages.md"):
                code, _, err = run("guard", ev("Bash", {"command": command}), mproj)
                check("messages: shell read passes: %s" % command, code == 0, err)
            ask = load_json_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "settings.json")).get("permissions", {}).get("ask", [])
            check("messages: settings.json asks before an Edit of the file", "Edit(.claude/hook-messages.md)" in ask, str(ask))

            # (마) selfcheck says so when the file is missing, and is silent when it is there
            sproj = tempfile.mkdtemp(prefix="hookmsgself-")
            try:
                os.makedirs(os.path.join(sproj, ".claude"))
                shutil.copyfile(os.path.join(os.path.dirname(HOOK), "..", ".claude", "settings.json"), os.path.join(sproj, ".claude", "settings.json"))
                with open(os.path.join(sproj, ".claude", "settings.local.json"), "w", encoding="utf-8") as f:
                    json.dump({"enabledPlugins": {"open-items@borry-claude-harness": True}}, f)
                env = {"CLAUDE_CONFIG_DIR": mconfig}
                code, out, err = run("selfcheck", {}, sproj, extra_env=env, messages=False)
                lines = out.splitlines()
                check("messages: selfcheck without the file prints one warning line", code == 0 and len(lines) == 1 and lines[0].startswith("하네스 훅 경고")
                      and ".claude/hook-messages.md" in lines[0], out + err)
                code, out, err = run("selfcheck", {}, sproj, extra_env=env)
                check("messages: selfcheck with the file is silent", code == 0 and out == "", out + err)
                # a missing deny rule with no message file: the short notice stands in for the text, and the file warning still comes
                data = load_json_file(os.path.join(sproj, ".claude", "settings.json"))
                data["permissions"]["deny"] = [r for r in data["permissions"]["deny"] if r != "Agent(claude)"]
                with open(os.path.join(sproj, ".claude", "settings.json"), "w", encoding="utf-8") as f:
                    json.dump(data, f)
                os.remove(os.path.join(sproj, MESSAGES_REL))
                code, out, err = run("selfcheck", {}, sproj, extra_env=env, messages=False)
                lines = out.splitlines()
                put_messages(sproj)
                check("messages: without the file a missing deny rule gives the short notice, then the file warning",
                      code == 0 and lines[:1] == [default_notice("session-deny-missing")] and len(lines) == 2 and ".claude/hook-messages.md" in lines[1], out + err)
                shutil.copyfile(os.path.join(os.path.dirname(HOOK), "..", ".claude", "settings.json"), os.path.join(sproj, ".claude", "settings.json"))
                # the notices degrade to the short notice when a name is missing; the rest of the session start stays
                with open(os.path.join(sproj, "HANDOFF.md"), "wb") as f:
                    f.write("# 세션 인수인계\n\n작성 시각: 2026-11-26\n읽은 시각: 2026-11-27\n쓴 세션: 9f0b4edb\n\n- 본문\n".encode("utf-8"))
                os.remove(os.path.join(sproj, MESSAGES_REL))
                code, out, err = run("selfcheck", {}, sproj, extra_env=env, messages=False)
                lines = out.splitlines()
                check("messages: without the file the session notices still come, as short notices",
                      code == 0 and len(lines) == 2 and lines[1] == default_notice("session-handoff-note"), out + err)
            finally:
                shutil.rmtree(sproj, ignore_errors=True)

            # (바) lint: a name the code uses but the file lacks, a name the file has but the code does not use, a section without a description
            lroot = tempfile.mkdtemp(prefix="hooklint-")
            try:
                lint = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lint-harness.py")
                os.makedirs(os.path.join(lroot, "scripts"))
                os.makedirs(os.path.join(lroot, ".claude"))
                shutil.copyfile(HOOK, os.path.join(lroot, "scripts", "harness-hook.py"))
                lint_path = os.path.join(lroot, MESSAGES_REL)

                def lint_lines(text):
                    if text is None:
                        if os.path.exists(lint_path):
                            os.remove(lint_path)
                    else:
                        with open(lint_path, "wb") as f:
                            f.write(text.encode("utf-8"))
                    p = subprocess.run([sys.executable, lint, lroot], capture_output=True, cwd=lroot)
                    return [l for l in p.stdout.decode("utf-8").splitlines() if "hook-messages" in l]

                good = lint_lines(real_text)
                check("lint: the real message file passes the new check", good == [], str(good))
                no_doc = re.sub(r"^## doc-guard\n.*?(?=^## )", "", real_text, count=1, flags=re.M | re.S)
                found = lint_lines(no_doc)
                check("lint: a name the code uses but the file lacks is an error", any("doc-guard" in l for l in found), str(found))
                found = lint_lines(real_text + "\n## unused-name\n> 아무 데서도 안 씀\n\n문구\n")
                check("lint: a name the file has but the code does not use is an error", any("unused-name" in l for l in found), str(found))
                found = lint_lines(real_text.replace("## repeat-main\n> ", "## repeat-main\n", 1))
                check("lint: a section without a description line is an error", any("repeat-main" in l and "설명" in l for l in found), str(found))
                found = lint_lines(real_text + "\n## repeat-main\n> 겹침\n\n문구\n")
                check("lint: a duplicated name is an error", any("repeat-main" in l for l in found), str(found))
                found = lint_lines(None)
                check("lint: a missing file is an error while the hook exists", len(found) >= 1, str(found))
            finally:
                shutil.rmtree(lroot, ignore_errors=True)

            # (사) lint on a copy of the harness: the two agent deny rules must be in settings.json, every agent must keep omitClaudeMd: true
            repo = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
            croot = tempfile.mkdtemp(prefix="hooklintcopy-")
            try:
                copy = os.path.join(croot, "repo")
                shutil.copytree(repo, copy, ignore=shutil.ignore_patterns(".git", "__pycache__", "logs", ".scratch"))
                copy_lint = os.path.join(copy, "scripts", "lint-harness.py")
                copy_settings = os.path.join(copy, ".claude", "settings.json")
                copy_agent = os.path.join(copy, ".claude", "agents", "tester.md")

                def lint_errors():
                    p = subprocess.run([sys.executable, copy_lint, copy], capture_output=True, cwd=copy)
                    text = p.stdout.decode("utf-8")
                    return [l.strip() for l in text.split("[BUDGET]")[0].splitlines()[1:] if l.strip()]

                def put_deny(drop):
                    data = load_json_file(copy_settings)
                    data["permissions"]["deny"] = [r for r in data["permissions"]["deny"] if r not in drop]
                    with open(copy_settings, "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False)

                found = lint_errors()
                check("lint: a copy of the harness has neither deny-rule nor omitClaudeMd errors",
                      not any("Agent(" in l or "omitClaudeMd" in l for l in found), str(found))
                for rule in ("Agent(general-purpose)", "Agent(claude)"):
                    shutil.copyfile(os.path.join(repo, ".claude", "settings.json"), copy_settings)
                    put_deny({rule})
                    found = lint_errors()
                    check("lint: a settings.json without %s is an error" % rule, any(rule in l for l in found), str(found))
                    others = [r for r in ("Agent(general-purpose)", "Agent(claude)") if r != rule]
                    check("lint: the deny-rule error names only the missing rule (%s)" % rule, not any(o in l for l in found for o in others), str(found))
                shutil.copyfile(os.path.join(repo, ".claude", "settings.json"), copy_settings)
                with open(os.path.join(copy, ".claude", "agents", "tester.md"), "rb") as f:
                    tester_raw = f.read()
                for label, old, new in (("missing", b"omitClaudeMd: true", b"note: none"), ("false", b"omitClaudeMd: true", b"omitClaudeMd: false")):
                    with open(copy_agent, "wb") as f:
                        f.write(tester_raw.replace(old, new, 1))
                    found = lint_errors()
                    check("lint: an agent whose omitClaudeMd is %s is an error" % label, any("tester.md" in l and "omitClaudeMd" in l for l in found), str(found))
            finally:
                shutil.rmtree(croot, ignore_errors=True)
        finally:
            shutil.rmtree(mproj, ignore_errors=True)
            shutil.rmtree(mconfig, ignore_errors=True)
            for rsid in rsids:
                try:
                    os.remove(os.path.join(tempfile.gettempdir(), "harness-hook-%s.json" % rsid))
                except OSError:
                    pass

        # --- .rgignore: the Grep tool must not list HANDOFF.md lines on a path-less search ---
        repo_root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        def rg_lines(path):
            with open(path, "rb") as f:
                return [l.strip() for l in f.read().decode("utf-8").splitlines()]
        check(".rgignore: the harness root has the file with a HANDOFF.md line", os.path.isfile(os.path.join(repo_root, ".rgignore")) and "HANDOFF.md" in rg_lines(os.path.join(repo_root, ".rgignore")))
        sh = shutil.which("sh")
        check(".rgignore: sh is available to run the installer", sh is not None)
        if sh:
            installer = os.path.join(repo_root, "scripts", "install-into-project.sh")
            irun = tempfile.mkdtemp(prefix="hookinst-")
            try:
                def install(name, seed=None):
                    target = os.path.join(irun, name)
                    os.makedirs(target)
                    if seed is not None:
                        with open(os.path.join(target, ".rgignore"), "wb") as f:
                            f.write(seed)
                    subprocess.run([sh, installer, target, "--no-plugins", "--force"], capture_output=True, timeout=120)
                    rg = os.path.join(target, ".rgignore")
                    return rg_lines(rg) if os.path.isfile(rg) else None, (open(rg, "rb").read() if os.path.isfile(rg) else b"")
                lines_new, _ = install("new")
                check(".rgignore: the installer puts the file into a project that has none", lines_new is not None and "HANDOFF.md" in lines_new, str(lines_new))
                lines_add, raw_add = install("add", b"node_modules/")
                check(".rgignore: an existing file keeps its lines and gets HANDOFF.md appended on its own line", lines_add == ["node_modules/", "HANDOFF.md"] and b"\r" not in raw_add, str(lines_add))
                lines_has, raw_has = install("has", b"/HANDOFF.md\r\nbuild/\r\n")
                check(".rgignore: an existing file that already lists HANDOFF.md is left byte for byte", raw_has == b"/HANDOFF.md\r\nbuild/\r\n", repr(raw_has))
            finally:
                shutil.rmtree(irun, ignore_errors=True)

    finally:
        shutil.rmtree(project, ignore_errors=True)
        try:
            os.remove(state_file)
        except OSError:
            pass
    print("%d passed, %d failed" % (PASSED, FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
