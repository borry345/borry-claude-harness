#!/usr/bin/env python3
"""Tests for scripts/harness-hook.py: runs it as a subprocess with crafted events in a temp project.

  python scripts/test-harness-hook.py

Prints "N passed, M failed"; exit code 1 on any failure.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

HOOK = os.environ.get("HARNESS_HOOK_UNDER_TEST") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness-hook.py")
PASSED = FAILED = 0


def run(mode, event, project, raw=None, extra_env=None):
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
MSG_OLDLOG = "RUN_LOG.md는 2026-11-21 이전의 실행 기록이라 읽지 않습니다 — 사고는 INCIDENTS.md, 결정은 DECISIONS.md를 보세요\n옛 항목이 꼭 필요하면 사용자에게 그 부분을 요청하세요"
MSG_PMDOC = "이 문서는 PM용이라 하위 에이전트는 읽지 않습니다 — 호출한 쪽의 지시와 자기 정의 파일을 따르세요\n꼭 필요한 내용이 있으면 보고에 적어 PM에게 요청하세요"
MSG_PROTECTED = "지시 문서는 스크립트로 고칠 수 없습니다 — doc_gate로 제안하세요"

FULL_PROMPT = "[구현 디스패치]\n" + "\n".join("## " + h for h in
              ["역할", "파일 소유권", "검증 재현성", "결정성", "기준선", "금지", "보고 형식", "읽기 범위"])


def main():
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
        check("blocked dispatch is not logged", rows(project, "dispatch.tsv") == [])
        code, out, _ = run("dispatch-check", ev("Agent", {"prompt": FULL_PROMPT, "description": "impl", "subagent_type": "g"}), project)
        check("dispatch-check passes full prompt", code == 0 and out == "")
        code, _, _ = run("dispatch-check", ev("Agent", {"prompt": "just research", "description": "r", "subagent_type": "Explore"}), project)
        check("dispatch-check ignores non-marker", code == 0)
        newmd = os.path.join(project, "NOTES.md")
        code, _, err = run("md-guard", ev("Write", {"file_path": newmd}), project)
        check("md-guard blocks unregistered md", code == 2 and "md 가드" in err)
        code, _, _ = run("md-guard", ev("Write", {"file_path": os.path.join(project, "SPEC.md")}), project)
        check("md-guard allows root doc", code == 0)
        code, _, _ = run("md-guard", ev("Write", {"file_path": os.path.join(project, "INCIDENTS.md")}), project)
        check("md-guard allows new INCIDENTS.md", code == 0)
        code, _, err = run("md-guard", ev("Write", {"file_path": os.path.join(project, "RUN_LOG.md")}), project)
        check("md-guard blocks new RUN_LOG.md", code == 2 and "md 가드" in err)
        code, _, _ = run("md-guard", None, project, raw=b"not json")
        check("bad stdin fails open", code == 0)

        # --- F2 dispatch log ---
        for i in range(1, 5):
            code, out, _ = run("dispatch-check", ev("Agent", {"prompt": "q", "description": "same job", "subagent_type": "Explore",
                               "model": "haiku", "run_in_background": True}), project)
            msg = context_of(out)
            if i < 4:
                check("attempt %d silent" % i, code == 0 and out == "", out)
            else:
                check("attempt 4 warns without blocking", code == 0 and msg == "같은 대상 4회차 호출입니다 — 멈추고 사용자에게 판단을 요청하세요(하위 에이전트는 사용자에게 물을 수 없습니다)", out)
        r = [x for x in rows(project, "dispatch.tsv") if x[5] == "same job"]
        check("attempt numbers 1..4", [x[6] for x in r] == ["1", "2", "3", "4"], str(r))
        check("dispatch row fields", r[0][1] == "dispatch" and r[0][3] == "Explore" and r[0][4] == "haiku" and r[0][7] == "true")
        run("dispatch-check", ev("Agent", {"prompt": "q", "description": "other job", "subagent_type": "Explore"}), project)
        check("other description counts separately", rows(project, "dispatch.tsv")[-1][6] == "1")
        run("agent-done", ev("Agent", {"description": "d", "subagent_type": "Explore"}, tool_response={
            "status": "completed", "agentId": "a1", "agentType": "Explore", "totalDurationMs": 1234, "totalTokens": 99,
            "totalToolUseCount": 3, "resolvedModel": "m"}), project)
        r = rows(project, "dispatch.tsv")[-1]
        check("done row", r[1] == "done" and r[2] == "a1" and r[8] == "99" and r[9] == "1234" and r[10] == "3", str(r))
        run("agent-done", ev("Agent", {"description": "d", "subagent_type": "Explore"}, tool_response={
            "status": "async_launched", "isAsync": True, "agentId": "a2", "description": "d"}), project)
        r = rows(project, "dispatch.tsv")[-1]
        check("launched row", r[1] == "launched" and r[2] == "a2" and r[8] == "", str(r))
        tpath = os.path.join(project, "agent.jsonl")
        with open(tpath, "w", encoding="utf-8") as f:
            f.write(json.dumps({"timestamp": "2026-01-01T00:00:00.000Z", "type": "user"}) + "\n")
            f.write(json.dumps({"timestamp": "2026-01-01T00:00:05.500Z", "message": {"usage": {
                "input_tokens": 10, "output_tokens": 20, "cache_read_input_tokens": 70}}}) + "\n")
        run("agent-stop", {"session_id": sid, "agent_id": "a2", "agent_type": "Explore", "agent_transcript_path": tpath}, project)
        r = rows(project, "dispatch.tsv")[-1]
        check("stopped row leaves tokens blank", r[1] == "stopped" and r[2] == "a2" and r[8] == "" and r[9] == "", str(r))
        run("agent-stop", {"session_id": sid, "agent_id": "a3", "agent_type": "X", "agent_transcript_path": "nope"}, project)
        r = rows(project, "dispatch.tsv")[-1]
        check("stopped row without transcript", r[1] == "stopped" and r[8] == "" and r[9] == "", str(r))

        # --- F3a INCIDENTS (PM only) ---
        sub = {"agent_id": "ag1", "agent_type": "Explore"}
        cases = [("Read", {"file_path": "C:\\p\\INCIDENTS.md"}), ("Grep", {"pattern": "x", "path": "INCIDENTS.md"}),
                 ("Glob", {"pattern": "**/incidents.md"}), ("Bash", {"command": "tail -5 INCIDENTS.md"})]
        for tool, inp in cases:
            code, _, err = run("guard", ev(tool, inp, **sub), project)
            check("subagent %s INCIDENTS blocked" % tool, code == 2 and MSG_RUNLOG in err, err)
            code, _, _ = run("guard", ev(tool, inp), project)
            check("main %s INCIDENTS allowed" % tool, code == 0)
        code, _, _ = run("guard", ev("Read", {"file_path": "/p/DECISIONS.md"}, **sub), project)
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
                  "ls RUN_LOG.md", "wc -l RUN_LOG.md", "git commit -m \"update RUN_LOG.md head\"", "cat CHANGELOG.md",
                  "git show --stat HEAD", "wc -l RUN_LOG.md | head -1"]:
            old_allowed(c[:30], "Bash", {"command": c})
        code, _, _ = run("guard", ev("Read", {"file_path": "/p/DECISIONS.md"}), project)
        check("main reads other file", code == 0)

        # --- F3a2 PM-only documents (HANDOFF, ORCHESTRATION) ---
        pmcases = [("Read", {"file_path": "C:\\p\\HANDOFF.md"}), ("Read", {"file_path": "/p/orchestration.md"}),
                   ("Grep", {"pattern": "x", "path": "HANDOFF.md"}), ("Glob", {"pattern": "**/ORCHESTRATION.md"}),
                   ("Bash", {"command": "cat ORCHESTRATION.md"})]
        for tool, inp in pmcases:
            name = [v for v in inp.values() if "andoff" in v.lower() or "rchestration" in v.lower() or "HANDOFF" in v][0]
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
        bad = ["python -c \"open('ORCHESTRATION.md','w').write('x')\"", "python3 - <<'EOF'\nopen('CLAUDE.md','a')\nEOF",
               "node -e \"fs.writeFileSync('.claude\\\\agents\\\\x.md','')\"", "perl -pi -e 's/a/b/' HANDOFF.md",
               "bash -c 'echo hi > .claude/settings.json'", "powershell -Command \"Set-Content .claude/skills/a/SKILL.md x\"",
               "py -3 -c \"open('coding_guide.md','w')\""]
        for c in bad:
            code, _, err = run("guard", ev("Bash", {"command": c}), project)
            check("blocks: %s" % c[:40], code == 2 and MSG_PROTECTED in err, err)
        code, _, _ = run("guard", ev("Bash", {"command": bad[0]}, **sub), project)
        check("subagent also blocked", code == 2)
        good = ["cat CLAUDE.md", "grep -n x ORCHESTRATION.md", "head -20 HANDOFF.md", "git diff .claude/settings.json",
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
                  "grep -rn 'RUN_LOG.md' README.md CHANGELOG.md", "grep -e 'RUN_LOG.md' CHANGELOG.md", "rg 'RUN_LOG.md' scripts",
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
        for c in ["python scripts/lint-harness.py --slugs ORCHESTRATION.md", "python -I scripts/lint-harness.py RUN_LOG.md",
                  "python3 ./scripts/incidents.py add HANDOFF.md", "python scripts/split-doc.py ORCHESTRATION.md --dry-run",
                  "python scripts/harness-hook.py selfcheck HANDOFF.md", "python scripts/test-harness-hook.py ORCHESTRATION.md",
                  "python scripts/test-split-doc.py RUN_LOG.md", "cd /x/borry-claude-harness && python /x/borry-claude-harness/scripts/lint-harness.py ORCHESTRATION.md RUN_LOG.md",
                  "python scripts/incidents.py add <<'EOF'\nHANDOFF.md mentioned in a body\nEOF", "bash scripts/checkpoint-commit.sh 'msg about RUN_LOG.md'"]:
            allowed("harness tool: " + c[:50].replace("\n", " "), c)
            allowed("harness tool: " + c[:50].replace("\n", " "), c, "sub")
        for c in ["python .scratch/lint-harness.py ORCHESTRATION.md", "python tools/incidents.py HANDOFF.md", "python scripts/other.py ORCHESTRATION.md",
                  "python scripts/lint-harness.py && python .scratch/x.py ORCHESTRATION.md"]:
            blocked("not a harness tool: " + c[:50], c, "sub")
        blocked("harness tool name elsewhere is no pass", "python -c \"print(open('HANDOFF.md').read())\" scripts/lint-harness.py", "sub")
        # subagents and the PM-only documents: the same per-command judgement
        for c in ["wc -l HANDOFF.md ORCHESTRATION.md", "ls HANDOFF.md", "git add ORCHESTRATION.md", "git commit -m 'HANDOFF.md fix'",
                  "grep -n 'ORCHESTRATION.md' README.md", "cp HANDOFF.md .scratch/h.md", "sed -i 's/ORCHESTRATION.md/x/' README.md",
                  "echo 'see INCIDENTS.md'", "cmp HANDOFF.md .scratch/h.md", "git log --oneline -- INCIDENTS.md", "test -f INCIDENTS.md",
                  "claude -p 'read ORCHESTRATION.md'", "mkdir -p x && cp CHANGELOG.md x/"]:
            allowed("sub no content: " + c[:44], c, "sub")
        for c in ["cat HANDOFF.md", "head -20 ORCHESTRATION.md", "grep -n x ORCHESTRATION.md", "sed -n 1,9p INCIDENTS.md", "./show.sh HANDOFF.md",
                  "F=\"CLAUDE.md HANDOFF.md ORCHESTRATION.md\"; grep -n x $F", "git show HEAD:ORCHESTRATION.md", "cat a.md | head; tail INCIDENTS.md",
                  "od -c ORCHESTRATION.md"]:
            blocked("sub printer: " + c[:44].replace("\n", " "), c, "sub")
            allowed("PM may: " + c[:44].replace("\n", " "), c)
        for c in ["python -c \"open('HANDOFF.md')\"", "python - <<'EOF'\nprint(open('ORCHESTRATION.md').read())\nEOF"]:
            blocked("sub script mentioning a PM document: " + c[:30].replace("\n", " "), c, "sub")
        # the PM may still run a heredoc script that touches the old log (appending); it was never judged inside heredocs
        allowed("PM heredoc script for the old log", "python -I - <<'EOF'\nopen('RUN_LOG.md','a').write('x')\nEOF")
        # Grep and Glob tools: the target counts, the search pattern does not
        allowed("grep pattern names the log", {"pattern": "RUN_LOG.md|x", "path": "CHANGELOG.md"}, "main", "Grep")
        allowed("grep pattern names the log, directory path", {"pattern": "RUN_LOG\\.md", "path": "."}, "main", "Grep")
        blocked("grep path is the log", {"pattern": "x", "path": "C:\\p\\RUN_LOG.md"}, "main", "Grep")
        blocked("grep glob is the log", {"pattern": "x", "glob": "RUN_LOG.md"}, "main", "Grep")
        allowed("sub grep pattern names a PM document", {"pattern": "ORCHESTRATION.md", "path": "CHANGELOG.md"}, "sub", "Grep")
        allowed("sub grep pattern names INCIDENTS", {"pattern": "INCIDENTS\\.md|HANDOFF.md", "glob": "*.md"}, "sub", "Grep")
        blocked("sub grep path is a PM document", {"pattern": "x", "path": "HANDOFF.md"}, "sub", "Grep")
        blocked("sub grep glob brace list holds one", {"pattern": "x", "glob": "{CLAUDE.md,ORCHESTRATION.md}"}, "sub", "Grep")
        blocked("sub glob tool names INCIDENTS", {"pattern": "**/INCIDENTS.md"}, "sub", "Glob")

        # --- protected write: the same reasoning, and fixtures in temp folders are not the real documents ---
        for c in ["git commit -m 'fix CLAUDE.md' && python -c \"print(1)\"", "git add .claude/settings.json && python -c \"print(1)\"",
                  "python scripts/lint-harness.py ORCHESTRATION.md && python -c \"print(1)\"", "echo 'edit HANDOFF.md' | python -c \"import sys; print(sys.stdin.read())\"",
                  "cat CLAUDE.md | python -c \"import sys; print(len(sys.stdin.read()))\"", "grep -n x ORCHESTRATION.md | sh -c 'wc -l'",
                  "P=$(mktemp -d); cd \"$P\" && printf 'x' > CLAUDE.md && python -c \"print(open('CLAUDE.md').read())\"",
                  "T=\"$TEMP/probe\"; mkdir -p \"$T\"; cd \"$T\" && printf 'x' > HANDOFF.md && python - <<'EOF'\nopen('HANDOFF.md','a').write('y')\nEOF",
                  "python - <<'EOF'\nopen('/tmp/fixture/CLAUDE.md','w').write('x')\nEOF",
                  "python -c \"open('C:/Users/u/AppData/Local/Temp/f/ORCHESTRATION.md','w')\"", "python -c \"open('.scratch/f/HANDOFF.md','w')\"",
                  "D=/c/Users/u/AppData/Local/Temp/z; python -c \"open('$D/.claude/settings.json','w')\""]:
            allowed("protected-write pass: " + c[:50].replace("\n", " "), c)
        for c in ["python -c \"open('ORCHESTRATION.md','w')\"", "python - <<'EOF'\nopen('CLAUDE.md','a')\nEOF", "git add x && python -c \"open('HANDOFF.md','w')\"",
                  "python -c \"open('/tmp/x','w')\"; python -c \"open('/home/u/proj/CLAUDE.md','w')\"", "T=/tmp/x; python -c \"open('$HOME/CLAUDE.md','w')\"",
                  "cd /tmp/x && cd /proj && python -c \"open('CLAUDE.md','w')\"", "sed -i 's/a/b/' HANDOFF.md && python -c \"print(1)\"",
                  "python -c \"print(1)\" > CLAUDE.md", "bash -c 'echo hi > ./docs/x/.claude/settings.json'"]:
            blocked("protected-write still blocks: " + c[:50].replace("\n", " "), c)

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
        # --- agent-notify (UserPromptSubmit) ---
        def note(i, status="completed", desc="bg job", tokens=21874, dur=2708, uses=1):
            return ("<task-notification> <task-id>%s</task-id> <tool-use-id>toolu_x</tool-use-id> <output-file>f</output-file> "
                    "<status>%s</status> <summary>Agent \"%s\" finished</summary> <usage><subagent_tokens>%s</subagent_tokens>"
                    "<tool_uses>%s</tool_uses><duration_ms>%s</duration_ms></usage> </task-notification>" % (i, status, desc, tokens, uses, dur))

        def notify(prompt):
            return run("agent-notify", {"session_id": sid, "hook_event_name": "UserPromptSubmit", "prompt": prompt}, project)

        before = len(rows(project, "dispatch.tsv"))
        code, out, err = notify("hello, plain prompt")
        check("plain prompt silent", code == 0 and out == "" and len(rows(project, "dispatch.tsv")) == before)
        run("agent-done", ev("Agent", {"description": "bg job", "subagent_type": "Explore", "run_in_background": True},
                             tool_response={"status": "async_launched", "isAsync": True, "agentId": "n1", "resolvedModel": "mm"}), project)
        before = len(rows(project, "dispatch.tsv"))
        code, out, _ = notify("system text\n" + note("n1"))
        r = rows(project, "dispatch.tsv")
        check("one notification, one done row", code == 0 and out == "" and len(r) == before + 1, str(r[-1]))
        check("done row numbers and lookup", r[-1][1] == "done" and r[-1][2] == "n1" and r[-1][8:11] == ["21874", "2708", "1"]
              and r[-1][3] == "Explore" and r[-1][4] == "mm" and r[-1][5] == "bg job", str(r[-1]))
        code, out, _ = notify(note("n1"))
        check("duplicate done skipped", code == 0 and out == "" and len(rows(project, "dispatch.tsv")) == before + 1)
        code, out, _ = notify(note("n2", desc="a") + "\n" + note("n3", desc="b", tokens=5, dur=6, uses=7))
        r = rows(project, "dispatch.tsv")
        check("two notifications, two rows", code == 0 and out == "" and len(r) == before + 3 and r[-1][2] == "n3" and r[-1][8] == "5", str(r[-2:]))
        code, out, _ = notify("<task-notification> garbage <task-id>zz</task-notification> <task-notification></task-notification>")
        check("malformed block skipped", code == 0 and out == "" and len(rows(project, "dispatch.tsv")) == before + 3)
        code, out, _ = notify(note("n4", status="failed"))
        r = rows(project, "dispatch.tsv")
        check("failed status keeps its own event", code == 0 and out == "" and r[-1][1] == "failed" and r[-1][2] == "n4", str(r[-1]))
        code, out, _ = run("agent-notify", None, project, raw=b"<task-notification> not json")
        check("bad stdin silent exit 0", code == 0 and out == "")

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
            MSG_GATE = ("하네스 안내: doc-gate 플러그인(선택)은 이 프로젝트 설정에서 켜져 있지 않습니다 — 지시 문서 수정 승인 창이 없습니다"
                        "(--plugin-dir로 시작했다면 설정에 흔적이 없으니 무시하세요)")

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
            check("selfcheck: nothing enabled warns for both, open-items first", code == 0 and lines == [MSG_OPEN, MSG_GATE], str(lines))
            write_json(user_settings, on("open-items", "doc-gate"))
            code, lines, _ = self_check()
            check("selfcheck: enabled at user level is silent", code == 0 and lines == [], str(lines))
            clear()
            write_json(local_settings, on("open-items"))
            code, lines, _ = self_check()
            check("selfcheck: open-items only in settings.local.json: only the optional doc-gate note", code == 0 and lines == [MSG_GATE], str(lines))
            write_json(local_settings, on("open-items", "doc-gate"))
            code, lines, _ = self_check()
            check("selfcheck: both in settings.local.json is silent", code == 0 and lines == [], str(lines))
            clear()
            with open(proj_settings, encoding="utf-8") as f:
                proj = json.load(f)
            proj.update(on("open-items"))
            write_json(proj_settings, proj)
            code, lines, _ = self_check()
            check("selfcheck: open-items only in project settings.json counts", code == 0 and lines == [MSG_GATE], str(lines))
            # the bug: an install record for some other project must not count as enabled here
            clear()
            write_json(records, {"version": 2, "plugins": {"open-items@borry-claude-harness": [{"scope": "local", "projectPath": "C:\\other\\project"}],
                                                          "doc-gate@borry-claude-harness": [{"scope": "user"}]}})
            code, lines, _ = self_check()
            check("selfcheck: installed elsewhere but off here warns", code == 0 and lines == [MSG_OPEN, MSG_GATE], str(lines))
            # explicit false: off, and the first file with an entry decides (local before project before user)
            clear()
            write_json(user_settings, on("open-items", "doc-gate"))
            write_json(local_settings, on("open-items", value=False))
            code, lines, _ = self_check()
            check("selfcheck: false in settings.local.json beats true at user level", code == 0 and lines == [MSG_OPEN], str(lines))
            clear()
            write_json(user_settings, on("open-items", "doc-gate", value=False))
            code, lines, _ = self_check()
            check("selfcheck: false at user level is off", code == 0 and lines == [MSG_OPEN, MSG_GATE], str(lines))
            write_json(local_settings, on("open-items", "doc-gate"))
            code, lines, _ = self_check()
            check("selfcheck: true in settings.local.json beats false at user level", code == 0 and lines == [], str(lines))
            # the marketplace suffix does not matter
            clear()
            write_json(local_settings, on("open-items", "doc-gate", market="some-fork"))
            code, lines, _ = self_check()
            check("selfcheck: another marketplace name still counts", code == 0 and lines == [], str(lines))
            write_json(local_settings, {"enabledPlugins": {"open-items-extra@borry-claude-harness": True, "xopen-items": True}})
            code, lines, _ = self_check()
            check("selfcheck: a different plugin name does not count", code == 0 and lines == [MSG_OPEN, MSG_GATE], str(lines))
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
            check("selfcheck: odd enabledPlugins shape means not enabled", code == 0 and lines == [MSG_OPEN, MSG_GATE], str(lines))
            clear()
            with open(user_settings, "w", encoding="utf-8") as f:
                f.write("{broken")
            write_json(local_settings, on("open-items", "doc-gate"))
            code, lines, _ = self_check()
            check("selfcheck: a broken user file does not hide an enabling local file", code == 0 and lines == [], str(lines))
            # the hook warning comes first, and plugin lines still appear when settings.json is gone
            clear()
            os.remove(proj_settings)
            code, lines, _ = self_check()
            check("selfcheck: hook warning first, plugin warnings after", code == 0 and len(lines) == 3 and lines[0].startswith("하네스 훅 경고") and lines[1:] == [MSG_OPEN, MSG_GATE], str(lines))
        finally:
            shutil.rmtree(config, ignore_errors=True)
            shutil.rmtree(proj2, ignore_errors=True)

        # --- stop-check (Stop) and its UserPromptSubmit fallback; the judge is a fake command, never a real model ---
        work = tempfile.mkdtemp(prefix="stopcheck-")
        fake = os.path.join(work, "fake-judge.py")
        with open(fake, "w", encoding="utf-8", newline="\n") as f:
            f.write("import os, sys, time\n"
                    "data = sys.stdin.buffer.read()\n"
                    "open(os.environ['FAKE_MARK'], 'ab').write(data + b'\\n--\\n')\n"
                    "time.sleep(float(os.environ.get('FAKE_SLEEP', '0')))\n"
                    "sys.stdout.buffer.write(os.environ['FAKE_OUT'].encode('utf-8'))\n"
                    "sys.exit(int(os.environ.get('FAKE_EXIT', '0')))\n")
        mark = os.path.join(work, "judge-called.txt")
        sc_sids = []

        def tline(obj):
            return json.dumps(obj, ensure_ascii=False)

        def user(text, uid, **extra):
            d = {"type": "user", "uuid": uid, "message": {"role": "user", "content": text}}
            d.update(extra)
            return d

        def tool_result(uid):
            return {"type": "user", "uuid": uid, "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "x", "content": "ok"}]}}

        def asst(uid, text=None, tool=None, inp=None):
            blocks = []
            if text is not None:
                blocks.append({"type": "text", "text": text})
            if tool:
                blocks.append({"type": "tool_use", "id": "tu-" + uid, "name": tool, "input": inp or {}})
            return {"type": "assistant", "uuid": uid, "message": {"role": "assistant", "content": blocks}}

        PLUGIN = {"type": "attachment", "uuid": "pl", "attachment": {"type": "mcp_instructions_delta", "addedNames": ["claude.ai Claude Docs", "open-items"]}}
        FEEDBACK = user("Stop hook feedback:\n[python x stop-check]: 방금 답에 사용자 결정 요청이 있는데", "fb", isMeta=True, rowSource="hook")
        TOOL = "mcp__open-items__open_items"
        YES = '{"result": "{\\"needs_decision\\": true, \\"question\\": \\"A안과 B안 중 무엇으로 갈까요?\\"}", "total_cost_usd": 0.0004}'
        NO = '{"result": "{\\"needs_decision\\": false, \\"question\\": \\"\\"}"}'
        REPLY = "정리했습니다.\n\nA안과 B안 중 어느 쪽으로 진행할까요? 한글 확인 ✔"

        def new_session():
            s = "s-" + uuid.uuid4().hex
            sc_sids.append(s)
            return s

        def transcript(entries):
            path = os.path.join(work, "t-%s.jsonl" % uuid.uuid4().hex)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(tline(e) for e in entries) + "\n")
            return path

        def stop(entries, sess=None, judge_out=YES, active=False, env=None, reply=REPLY, path=None):
            sess = sess or new_session()
            if os.path.exists(mark):
                os.remove(mark)
            e = {"FAKE_MARK": mark, "FAKE_OUT": judge_out, "HARNESS_STOP_JUDGE_CMD": json.dumps([sys.executable, fake])}
            e.update(env or {})
            event = {"session_id": sess, "hook_event_name": "Stop", "stop_hook_active": active, "last_assistant_message": reply,
                     "transcript_path": path or transcript(entries)}
            code, out, err = run("stop-check", event, project, extra_env=e)
            return code, out, err, os.path.exists(mark), event

        base = [PLUGIN, user("결정해 줘", "u1"), asst("a1", REPLY)]

        code, out, err, called, _ = stop(base, active=True)
        check("stop-check: stop_hook_active passes without the judge", code == 0 and err == "" and not called, err)
        code, out, err, called, _ = stop(base, env={"HARNESS_STOP_JUDGE": "1"})
        check("stop-check: recursion marker passes without the judge", code == 0 and err == "" and not called, err)
        rec = [PLUGIN, user("결정해 줘", "u1"), asst("a1", tool=TOOL, inp={"ask": "A안 B안 선택"}), tool_result("r1"), asst("a2", REPLY)]
        code, out, err, called, _ = stop(rec)
        check("stop-check: recorded via open_items ask passes, judge not invoked", code == 0 and err == "" and not called, err)
        code, out, err, called, _ = stop([PLUGIN, user("결정해 줘", "u1"), asst("a1", tool="AskUserQuestion", inp={"questions": []}), tool_result("r1"), asst("a2", REPLY)])
        check("stop-check: recorded via AskUserQuestion passes, judge not invoked", code == 0 and err == "" and not called, err)
        code, out, err, called, _ = stop([PLUGIN, user("p", "u1"), asst("a1", tool=TOOL, inp={"plan": "1\n2"}), tool_result("r1"), asst("a2", REPLY)])
        check("stop-check: open_items without ask is not a recording", called and code == 2, err)
        code, out, err, called, _ = stop([PLUGIN, user("p", "u1"), asst("a1", tool=TOOL, inp={"ask": "  "}), tool_result("r1"), asst("a2", REPLY)])
        check("stop-check: open_items with a blank ask is not a recording", called and code == 2, err)
        code, out, err, called, _ = stop([PLUGIN, user("p", "u1"), asst("a1", tool="Bash", inp={"ask": "x"}), tool_result("r1"), asst("a2", REPLY)])
        check("stop-check: an unrelated tool with an ask field is not a recording", called and code == 2, err)

        code, out, err, called, ev_ = stop(base)
        check("stop-check: judge yes blocks with the question on stderr", code == 2 and "A안과 B안 중 무엇으로 갈까요?" in err
              and err.startswith("방금 답에 사용자 결정 요청이 있는데 결정 대기에 올리지 않았습니다") and called, err)
        check("stop-check: block message stays short", len(err) < 250, str(len(err)))
        with open(mark, "rb") as f:
            seen = f.read().decode("utf-8")
        check("stop-check: Korean reply round-trips to the judge", "<assistant_message>" in seen and "A안과 B안 중 어느 쪽으로 진행할까요? 한글 확인 ✔" in seen, seen)
        long_reply = "가" * 3000 + "끝문장"
        stop(base, reply=long_reply)
        with open(mark, "rb") as f:
            seen = f.read().decode("utf-8")
        check("stop-check: judge sees only the last 1500 characters", seen.count("가") == 1497 and "끝문장" in seen, str(seen.count("가")))
        code, out, err, called, _ = stop(base, judge_out=NO)
        check("stop-check: judge no passes silently", code == 0 and err == "" and called)
        code, out, err, called, _ = stop(base, judge_out='{"needs_decision": true, "question": "plain json, no envelope?"}')
        check("stop-check: plain JSON judge output is accepted", code == 2 and "plain json, no envelope?" in err, err)
        for label, e in (("garbage output", {"FAKE_OUT": "I think maybe yes"}), ("empty output", {"FAKE_OUT": ""}),
                         ("non-boolean verdict", {"FAKE_OUT": '{"needs_decision": "true", "question": "q"}'}),
                         ("missing key", {"FAKE_OUT": '{"question": "q"}'}),
                         ("judge exits 1", {"FAKE_EXIT": "1"}),
                         ("timeout", {"FAKE_SLEEP": "5", "HARNESS_STOP_JUDGE_TIMEOUT": "0.5"}),
                         ("missing command", {"HARNESS_STOP_JUDGE_CMD": json.dumps([os.path.join(work, "no-such-judge")])}),
                         ("broken command setting", {"HARNESS_STOP_JUDGE_CMD": "{not json"})):
            e = dict({"FAKE_OUT": YES}, **e)
            code, out, err, called, _ = stop(base, env=e)
            check("stop-check: %s fails open silently" % label, code == 0 and err == "" and out == "", err)
        code, out, err, called, _ = stop([user("결정해 줘", "u1"), asst("a1", REPLY)])
        check("stop-check: no open-items tool in the transcript passes, judge not invoked", code == 0 and err == "" and not called, err)
        code, out, err, called, _ = stop([{"type": "attachment", "uuid": "d", "attachment": {"type": "deferred_tools_delta", "addedNames": ["WebSearch", TOOL]}},
                                          user("p", "u1"), asst("a1", REPLY)])
        check("stop-check: a deferred tool list naming open_items counts as available", code == 2 and called, err)
        code, out, err, called, _ = stop([user("p", "u0"), asst("a0", tool=TOOL, inp={"plan": "1"}), tool_result("r0"), user("q", "u1"), asst("a1", REPLY)])
        check("stop-check: an earlier open_items call proves availability", code == 2 and called, err)
        code, out, err, called, _ = stop(base, path=os.path.join(work, "missing.jsonl"))
        check("stop-check: unreadable transcript fails open", code == 0 and err == "" and not called, err)
        code, out, err, called, _ = stop(base, reply="  ")
        check("stop-check: empty reply passes without the judge", code == 0 and not called)
        code, _, err = run("stop-check", None, project, raw=b"not json", extra_env={"HARNESS_STOP_JUDGE_CMD": json.dumps([sys.executable, fake])})
        check("stop-check: bad stdin fails open silently", code == 0 and err == "", err)

        # the turn boundary
        before = [PLUGIN, user("첫 질문", "u1"), asst("a1", tool=TOOL, inp={"ask": "예전 결정"}), tool_result("r1"), asst("a2", "답"),
                  user("다음 질문", "u2"), asst("a3", REPLY)]
        code, out, err, called, _ = stop(before)
        check("turn: a recording before the previous real prompt does not count", called and code == 2, err)
        after_block = [PLUGIN, user("질문", "u1"), asst("a1", REPLY), FEEDBACK, asst("a2", tool=TOOL, inp={"ask": "A안 B안"}), tool_result("r2"), asst("a3", REPLY)]
        code, out, err, called, _ = stop(after_block)
        check("turn: a recording after an earlier Stop block in the same turn counts", code == 0 and not called, err)
        plain_fb = user("Stop hook feedback:\n[x]: y", "fb2")
        code, out, err, called, _ = stop([PLUGIN, user("질문", "u1"), asst("a1", REPLY), plain_fb, asst("a2", tool=TOOL, inp={"ask": "A안 B안"}), tool_result("r2"), asst("a3", REPLY)])
        check("turn: hook feedback without the isMeta flag does not start a turn either", code == 0 and not called, err)
        code, out, err, called, _ = stop([PLUGIN, user("질문", "u1"), asst("a1", tool=TOOL, inp={"ask": "A안 B안"}), tool_result("r1"), asst("a2", "기록함"),
                                          plain_fb, asst("a3", REPLY)])
        check("turn: a recording before hook feedback in the same turn still counts", code == 0 and not called, err)
        code, out, err, called, _ = stop([PLUGIN, user("앞선 프롬프트", "u0"),
                                          {"type": "user", "uuid": "u1", "message": {"role": "user", "content": [{"type": "text", "text": "블록 질문"}]}},
                                          asst("a1", tool=TOOL, inp={"ask": "z"}), tool_result("r1"), asst("a2", REPLY)])
        check("turn: a prompt given as text blocks starts the turn and tool_result entries do not", code == 0 and not called, err)
        code, out, err, called, _ = stop([PLUGIN, user("p", "u1"), asst("a1", tool=TOOL, inp={"ask": "z"}, text="t"), tool_result("r1"),
                                          user("작업 완료 알림", "u2", isMeta=True), asst("a2", REPLY)])
        check("turn: a meta user entry does not start a turn", code == 0 and not called, err)

        # the log
        lg = rows(project, "stop-check.tsv")
        check("stop-check log: one row per decision with a millisecond column", len(lg) > 10 and all(len(r) == 4 and r[3].isdigit() for r in lg), str(lg[:2]))
        check("stop-check log: decision names", {"skipped-active", "skipped-recorded", "skipped-no-plugin", "judged-yes", "judged-no", "judge-failed"} <= {r[2] for r in lg}, str({r[2] for r in lg}))

        # fallback on the next UserPromptSubmit
        def prompt_event(sess, path, text="다음"):
            return {"session_id": sess, "hook_event_name": "UserPromptSubmit", "prompt": text, "transcript_path": path}

        sess = new_session()
        entries = [PLUGIN, user("질문", "u1"), asst("a1", REPLY), FEEDBACK, asst("a2", REPLY)]
        path = transcript(entries)
        code, out, err, called, _ = stop(entries, sess=sess, path=path)
        check("fallback setup: the block was issued", code == 2 and called)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(tline(user("다른 일 해 줘", "u2")) + "\n" + tline(asst("a3", tool=TOOL, inp={"ask": "다른 턴의 결정"})) + "\n")
        code, out, err = run("agent-notify", prompt_event(sess, path), project)
        line = context_of(out)
        check("fallback: one prefixed line when the sent-back turn still recorded nothing",
              code == 0 and line is not None and line.startswith("[결정 대기 누락]") and "A안과 B안 중 무엇으로 갈까요?" in line and "\n" not in line.strip(), out)
        code, out, err = run("agent-notify", prompt_event(sess, path), project)
        check("fallback: said once only", code == 0 and out == "", out)
        check("fallback: pending note cleared from the state file", "stop_check" not in load_json_file(os.path.join(tempfile.gettempdir(), "harness-hook-%s.json" % sess)))
        sess = new_session()
        path = transcript(entries)
        stop(entries, sess=sess, path=path)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(tline(asst("a3", tool=TOOL, inp={"ask": "A안 B안"})) + "\n")
        code, out, err = run("agent-notify", prompt_event(sess, path), project)
        check("fallback: silent when the sent-back turn recorded the decision", code == 0 and out == "", out)
        check("fallback: note cleared when recorded", "stop_check" not in load_json_file(os.path.join(tempfile.gettempdir(), "harness-hook-%s.json" % sess)))
        code, out, err = run("agent-notify", prompt_event(new_session(), path), project)
        check("fallback: no block pending, no output", code == 0 and out == "")
        code, out, err = run("agent-notify", prompt_event(sess, os.path.join(work, "gone.jsonl")), project)
        check("fallback: unreadable transcript fails open", code == 0 and out == "")
        sess = new_session()
        stop(entries, sess=sess, path=path)  # this transcript already holds a recording: no block, so no note
        code, out, err = run("agent-notify", prompt_event(sess, path), project)
        check("fallback: no note without a block", code == 0 and out == "")
        # a block must not disturb the task-notification rows of agent-notify
        sess = new_session()
        entries2 = [PLUGIN, user("질문", "u1"), asst("a1", REPLY)]
        path2 = transcript(entries2)
        stop(entries2, sess=sess, path=path2)
        before = len(rows(project, "dispatch.tsv"))
        code, out, err = run("agent-notify", prompt_event(sess, path2, note("n9", desc="after block")), project)
        check("fallback: agent-notify still logs notifications in the same call", code == 0 and context_of(out) is not None and len(rows(project, "dispatch.tsv")) == before + 1, out)
        for s in sc_sids:
            try:
                os.remove(os.path.join(tempfile.gettempdir(), "harness-hook-%s.json" % s))
            except OSError:
                pass
        shutil.rmtree(work, ignore_errors=True)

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
