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
import uuid

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness-hook.py")
PASSED = FAILED = 0


def run(mode, event, project, raw=None):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=project)
    data = raw if raw is not None else json.dumps(event, ensure_ascii=False).encode("utf-8")
    p = subprocess.run([sys.executable, HOOK, mode], input=data, capture_output=True, env=env, cwd=project)
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")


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


def context_of(stdout):
    try:
        return json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
    except (ValueError, KeyError):
        return None


MSG_REPEAT = "같은 호출이 2회 연속 실패했습니다 — 다시 시도하지 말고 원인을 사용자에게 보고하세요"
MSG_REPEAT_SUB = "같은 호출이 2회 연속 실패했습니다 — 다시 시도하거나 명령을 바꿔 우회하지 말고, 두 실패의 출력을 근거로 BLOCKED로 보고하세요"
MSG_RUNLOG = "RUN_LOG.md는 PM 전용입니다 — 필요한 내용은 PM에게 요청하세요"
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
        for d in ("a.txt", "b.txt"):
            with open(os.path.join(project, d), "wb") as f:
                f.write(b"x\r\ny\r\n")
        newtxt = os.path.join(project, "c.txt")
        with open(newtxt, "wb") as f:
            f.write(b"p\nq\n")
        run("eol", ev("Write", {"file_path": newtxt}, tool_response={"type": "create"}), project)
        with open(newtxt, "rb") as f:
            check("eol converts new file to neighbour CRLF", f.read() == b"p\r\nq\r\n")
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

        # --- F3a RUN_LOG ---
        sub = {"agent_id": "ag1", "agent_type": "Explore"}
        cases = [("Read", {"file_path": "C:\\p\\RUN_LOG.md"}), ("Grep", {"pattern": "x", "path": "RUN_LOG.md"}),
                 ("Glob", {"pattern": "**/run_log.md"}), ("Bash", {"command": "tail -5 RUN_LOG.md"})]
        for tool, inp in cases:
            code, _, err = run("guard", ev(tool, inp, **sub), project)
            check("subagent %s RUN_LOG blocked" % tool, code == 2 and MSG_RUNLOG in err, err)
            code, _, _ = run("guard", ev(tool, inp), project)
            check("main %s RUN_LOG allowed" % tool, code == 0)
        code, _, _ = run("guard", ev("Read", {"file_path": "/p/DECISIONS.md"}, **sub), project)
        check("subagent reads other file", code == 0)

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
