#!/usr/bin/env python3
"""Claude Code hooks for the harness. Wired up in .claude/settings.json.

  python scripts/harness-hook.py md-guard   (PreToolUse, matcher Edit|Write)
  python scripts/harness-hook.py eol        (PostToolUse, matcher Edit|Write)
  python scripts/harness-hook.py dispatch-check  (PreToolUse, matcher Agent)
  python scripts/harness-hook.py selfcheck  (SessionStart)

md-guard stops the creation of a new markdown file outside the known places and asks for a
decision (edit an existing document, register a new one, or skip). It never blocks edits to
a file that already exists. eol makes a freshly written file follow the line endings of its
neighbours, because the Write tool always writes LF. dispatch-check reads the prompt of an
Agent call that starts with the implementation-dispatch marker and stops the call when one of
the eight blocks of the dispatch-implementer skill is missing. selfcheck prints a warning into the session
when the hooks above are not wired up; the shell command that calls it prints its own warning
when python itself is missing, since in that case none of these hooks can run.

Exit code 2 blocks the tool call and sends stderr to the model. Any internal error exits 0:
a broken hook must not stop work.
"""
import fnmatch
import json
import os
import sys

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
    "RUN_LOG.md": "실행 일지 — 디스패치·비용·실패·사고",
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


def line_endings(data):
    crlf = data.count(b"\r\n")
    return crlf, data.count(b"\n") - crlf


def neighbour_style(path):
    """The line ending used by most files of the same type in the same folder, or None."""
    folder, name = os.path.split(path)
    ext = os.path.splitext(name)[1].lower()
    crlf_files = lf_files = 0
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return None
    for other in names[:200]:
        full = os.path.join(folder, other)
        if other == name or os.path.splitext(other)[1].lower() != ext or not os.path.isfile(full):
            continue
        try:
            with open(full, "rb") as f:
                crlf, lf = line_endings(f.read(65536))
        except OSError:
            continue
        if crlf > lf:
            crlf_files += 1
        elif lf > crlf:
            lf_files += 1
    if crlf_files == lf_files:
        return None
    return b"\r\n" if crlf_files > lf_files else b"\n"


def eol(event):
    path = event.get("tool_input", {}).get("file_path") or ""
    if not path or not os.path.isfile(path) or relative(path, project_root()) is None:
        return 0
    with open(path, "rb") as f:
        data = f.read()
    if b"\0" in data:
        return 0
    crlf, lf = line_endings(data)
    response = event.get("tool_response")
    created = event.get("tool_name") == "Write" and isinstance(response, dict) and response.get("type") == "create"
    if crlf and lf:
        # A mixed file follows its own majority: the edit introduced the minority.
        style = b"\r\n" if crlf >= lf else b"\n"
    elif created:
        style = neighbour_style(path)
    else:
        # An existing file keeps its line endings even when its neighbours differ.
        return 0
    if style is None:
        return 0
    fixed = data.replace(b"\r\n", b"\n")
    if style == b"\r\n":
        fixed = fixed.replace(b"\n", b"\r\n")
    if fixed != data:
        with open(path, "wb") as f:
            f.write(fixed)
    return 0


def selfcheck():
    """Print one line per problem; print nothing when the hooks are in place."""
    sys.stdout.reconfigure(encoding="utf-8")
    root = project_root()
    try:
        with open(os.path.join(root, ".claude", "settings.json"), encoding="utf-8") as f:
            hooks = json.load(f).get("hooks", {})
    except (OSError, ValueError) as error:
        print("하네스 훅 경고: .claude/settings.json을 읽지 못했습니다 (%s). md 가드와 줄바꿈 맞춤이 꺼져 있습니다." % error)
        return 0
    for event, mode, label in (("PreToolUse", "md-guard", "md 가드"), ("PostToolUse", "eol", "줄바꿈 맞춤"),
                               ("PreToolUse", "dispatch-check", "구현 지시서 검사")):
        commands = [h.get("command", "") for group in hooks.get(event, []) for h in group.get("hooks", [])]
        if not any("harness-hook.py" in c and c.rstrip().endswith(mode) for c in commands):
            print("하네스 훅 경고: .claude/settings.json의 %s에 %s 훅이 없습니다. %s 기능이 꺼져 있습니다 — 하네스의 settings.json과 병합하세요." % (event, mode, label))
    return 0


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "selfcheck":
        return selfcheck()
    try:
        event = read_event()
        if mode == "md-guard":
            return md_guard(event)
        if mode == "eol":
            return eol(event)
        if mode == "dispatch-check":
            return dispatch_check(event)
    except Exception as error:  # a hook failure must never block the tool call
        sys.stderr.write("harness-hook %s: %r\n" % (mode, error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
