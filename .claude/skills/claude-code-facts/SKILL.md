---
name: claude-code-facts
description: Claude Code 동작에 대한 실측·공식 문서 확인 기록. 커스텀 에이전트 호출 경로(네이티브·우회·@ 멘션)와 프런트매터(tools·model·skills·hooks) 적용 여부, 중첩 호출, fork mode, 백그라운드 도구 목록, workspace trust, 권한 규칙(deny·ask·allow·경로 패턴), 공식 문서 인용 검증법, 미측정 항목. 에이전트 호출 방식이나 settings.json·훅을 정하거나 바꿀 때, 그리고 예상과 다르게 동작할 때 사용한다.
---

# Claude Code 동작 실측 기록

규칙이 아니라 근거 자료다. 각 항목은 실측이나 공식 문서 확인으로 얻은 것이고, 항목 안의 날짜는 확인한 날이다.

훅·플러그인·설정을 만들게 시킬 때 지시서에 Claude Code의 동작을 전제로 적는다면, 여기에 있는 것만 사실로 적고 나머지는 "미실측"이라고 적는다. 새로 잰 것은 여기에 더한다. 잴 때는 결과가 갈리는 입력을 쓴다.

## 에이전트 호출

- **커스텀 에이전트가 Agent 도구의 `subagent_type`으로 보이는지는 세션마다 다르다.** 버전과 실행 위치에 따라 갈리고 원인은 미확인이다. workspace trust는 원인이 아니다 — 공식 문서는 신뢰 전에도 "the subagent still runs, but Claude Code skips its frontmatter hooks"라고 적는다(2026-10-16). 세션을 시작할 때 목록을 확인한다.
- **보이면 그 타입으로 부른다(네이티브 경로).** 이 경로에서는 정의 파일의 `tools:`가 강제된다. `tools:`에 없는 `Edit`를 부르면 `No such tool available: Edit`가 온다(실측 2026-10-15).
- **`general-purpose`에 "정의 파일을 따르라"고 적어 부르는 길(옛 우회 경로)은 쓰지 않는다. 설정이 막는다.** 아래 측정은 그 이유로 남긴다. 이 경로에서 프런트매터는 프롬프트의 글일 뿐이다. `tools:`는 적용되지 않는다 — `tools: Read`만 둔 정의로 불렀는데 `Write`가 프롬프트도 오류도 없이 성공했다(실측 2026-10-16). `model:`도 무시된다. `skills:`·`hooks:`는 이 경로에서 따로 재지 않았고, 같다고 보고 쓴다. 따라서 이 경로에서 "도구를 빼서 막는다"는 강제가 아니다. 강제가 필요하면 `permissions.deny`나 훅을 쓴다.
- **`@` 멘션은 네이티브 경로다**(공식, 2026-10-16). 공식의 명시적 호출은 셋이다: 이름을 자연어로 부르기(위임 여부는 Claude가 판단), `@` 멘션("guarantees the subagent runs for one task"), `--agent`/`agent` 설정(세션 전체). 프런트매터 훅은 "Agent 도구 또는 `@` 멘션"에서 발화한다. `@` 멘션은 사용자가 프롬프트에 쓰는 행동이라 PM이 스스로 쓸 수 없다. 프런트매터가 반드시 적용돼야 하는 단계에서는 PM이 사용자에게 `@` 멘션 호출을 요청할 수 있다.
- **하위 에이전트가 띄운 하위 에이전트를 기다릴 수 있다고 믿을 수 없다.** team-lead 안에서 tester를 `run_in_background: false`로 불러도 비동기로 바뀌었다(관측 2026-10-08). 그 뒤 판정까지 마친 적도, 판정이 빈 채로 돌아온 적도 있다. 원인이 중첩 자체인지 fork mode인지는 확정하지 못했다. 공식 안내는 "중첩 위임이 필요하면 메인 대화에서 연달아 호출하라"이다. 그래서 이 하네스는 에이전트가 다른 에이전트를 부르는 구조를 전제하지 않고, 모든 호출이 PM에서 나간다. PM이 tester를 포그라운드로 부르면 같은 턴에 보고가 돌아온다(확인 2026-10-08, fork mode가 꺼진 세션 한정).
- **백그라운드 실행은 도구 목록을 한 번 더 거른다**(공식, 2026-10-15). 백그라운드 서브에이전트는 MCP 도구는 전부 유지하되 빌트인은 `Read`, `Grep`, `Glob`, `LSP`, `Bash`, `PowerShell`, `Edit`, `Write`, `NotebookEdit`, `WebFetch`, `WebSearch`, `TodoWrite`, `Skill`, `ToolSearch`, `EnterWorktree`, `ExitWorktree`, `Monitor`, `TaskStop`, `SendMessage`, `Artifact`(+보고용 `SubagentHandback`)만 남는다. 나머지는 `tools:`에 적어도 제거된다. `AskUserQuestion`·`Agent`·`ListAgents`가 빠지므로 백그라운드 서브에이전트는 사용자에게 직접 묻지 못한다.
- **`tools:`를 적은 에이전트는 MCP 도구도 이름으로 적어야 보인다**(실측 2026-12-04, 2.1.336). `mcp__open-items__open_items`나 `mcp__open-items__*`를 적는다. `tools:`가 없으면 그냥 보인다. 플러그인이 꺼진 세션에서는 오류 없이 그 도구만 빠진다.
- **쓰는 프런트매터 필드**: `omitClaudeMd`(에이전트 9개 전부. 이 필드가 `true`인 에이전트는 `CLAUDE.md`를 받지 않는다 — 실측 2026-11-21, 2.1.332에서 다시 확인), `skills`(tester의 `baseline-handoff`·`coding-guide`, implementer·team-lead의 `coding-guide`, spec-writer·tech-spec-writer의 `spec-writing`, incidents-summarizer의 `incidents-summary`). **아직 쓰지 않는 필드**: `disallowedTools`(허용목록을 다시 쓰지 않고 특정 도구만 제거. 둘 다 설정하면 `disallowedTools`가 먼저 적용된 뒤 `tools`가 해석된다), `permissionMode`, `maxTurns`, `isolation: worktree`, `memory`, `hooks`, `background`(그 에이전트를 백그라운드에 고정), `effort`, `autoCompactWindow`, `mcpServers`, `model: inherit`. `skills:`는 이름을 적은 스킬의 전문이 주입되므로(공식) 전부 프리로드하면 스킬을 둔 목적과 어긋난다. 선택적으로만 쓴다.
- **자동 모드에서 하위 에이전트의 보고는 `SubagentHandback` 도구로 전달된다**(공식, v2.1.271 이상. 실측 2026-11-25, 대화형). 이때 `SubagentStop`의 `last_assistant_message`와 `PostToolUse(Agent)`의 내용은 보고가 아니다. 플러그인 모듈의 `agent.report`는 `e.text`로 보고를 받는다 — 이 경로로 온 보고의 "확인하지 못한 것" 절을 플러그인이 읽었다.
- **Agent 결과의 `totalTokens`는 마지막 요청 한 번의 값이다**(공식, 2026-11-25). 실행 전체의 합이 아니므로 비용으로 읽지 않는다.
- **압축 뒤에도 기록 파일의 ID로 하위 에이전트를 재개할 수 있다**(실측 2026-11-25). 압축하면 PM의 목록에서 하위 에이전트가 사라지지만, `~/.claude/projects/<프로젝트>/<세션>/subagents/agent-<ID>.meta.json`의 ID로 `SendMessage`를 보내면 옛 맥락을 가진 채 재개된다. 짧게 답하라는 질문에 옛 최종 보고 전문이 다시 온 적이 있다(1회 관측).
- `permissions.deny`의 `Agent(general-purpose)`가 `general-purpose` 호출을 막는다. `subagent_type`을 생략한 호출도 같은 규칙에 걸린다(실측, 2.1.332).
- 막힌 뒤 모델은 우회하지 않고 사용자에게 되묻는다(실측, 2.1.332).
- 내장 에이전트 종류: `claude`, `Explore`, `general-purpose`, `Plan`, `statusline-setup`, `web-fetch`(실측, 2.1.332). `claude`는 문서상 "모든 도구를 가진 범용 catch-all"이고 `Agent(claude)` 거부 규칙이 막는다(실측).
- `Explore`·`Plan`·`web-fetch`는 `CLAUDE.md`를 받지 않는다(공식, `Explore`는 실측). `general-purpose`·`claude`는 받으므로 막는다.
- fork는 PM의 복제라 막지 않는다.
- `skills:` 미리 읽기는 스킬 본문을 도구 호출 없이 싣는다(실측, 2.1.332). 내장 에이전트는 미리 읽지 않는다.

## fork mode

- **fork mode가 포그라운드와 백그라운드를 가른다**(공식 sub-agents, 2026-11-02). "Interactive terminal session, VS Code, and desktop app sessions on your machine: to let Claude wait for a subagent, turn off fork mode, which is on by default." / "Fork mode is on by default from Claude Code v2.1.302, and in an interactive terminal session from v2.1.232." / "`claude -p` and the Agent SDK: the spawning subagent waits while fork mode is on. If you turn fork mode off, nested subagents start in the background instead."
- **켜졌는지 보는 법**(관측, 공식 문구 없음): Agent 도구에 `run_in_background` 파라미터가 있으면 꺼진 것이고 없으면 켜진 것이다. 세션을 시작할 때 한 번 본다.
- **끄는 레버는 `CLAUDE_CODE_FORK_SUBAGENT=0`이다**("`0` turns fork mode off in every kind of session"). 미실측이고 설정에 넣지 않는다. `env` 값은 workspace trust 수락 뒤에만 적용되어, 넣었는데 조용히 안 걸릴 수 있다.
- **`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`은 쓰지 않는다.** 모든 서브에이전트를 포그라운드로 돌려 병렬 실행이 직렬이 된다.
- **`Agent(fork)` deny로는 포그라운드를 얻지 못한다.** "Claude Code still runs the subagents Claude spawns in the background." fork를 막는 것과 포그라운드를 얻는 것은 다른 문제다.
- fork mode가 켜진 세션에서는 [위 "에이전트 호출"](#에이전트-호출)의 백그라운드 도구 거르기가 늘 적용된다.

## 훅

- **프로젝트 `settings.json`의 훅으로 파일 쓰기와 디스패치를 막을 수 있다**(실측 2026-11-18, 2.1.327, Windows, `claude -p`).
  - `PreToolUse` + `matcher: "Edit|Write"`: 훅 stdin JSON에 `tool_name`과 `tool_input.file_path`(절대 경로, 역슬래시)가 온다. exit 2면 파일이 만들어지지 않고 stderr가 모델에게 그대로 전달된다.
  - `PostToolUse` + 같은 matcher: 쓰기 직후 훅이 파일을 바꿔도 뒤따르는 `Edit`가 정상 동작한다. `Write`는 LF로 쓴다.
  - 하위 에이전트 호출의 도구 이름은 `Agent`이고 `tool_input` 키는 `description`·`prompt`·`subagent_type`(·`run_in_background`)이다. `matcher: "Agent"` 훅에서 `prompt` 본문을 검사해 exit 2로 디스패치를 막을 수 있다.
  - 하위 에이전트가 쓰는 파일에도 같은 훅이 걸린다.
- **Windows에서 훅 스크립트는 stdin을 바이트로 읽는다.** `json.load(sys.stdin)`으로 읽으면 한글이 깨져 한글 문자열 비교가 전부 실패한다. `sys.stdin.buffer.read().decode("utf-8")`로 읽고 stderr도 UTF-8로 맞춘다.
- **`~/.claude/` 아래 경로는 `-p`에서 쓰기가 거절된다.** "sensitive file"이라 `--allowedTools`를 줘도 같다. 실측 폴더는 그 밖에 둔다.
- **신뢰를 수락하지 않은 폴더의 `claude -p`에서도 프로젝트 `settings.json`의 훅은 실행됐다**(2026-11-18. `permissions.allow`는 무시된다는 경고가 떴다). 공식 문서는 대화형 세션에서는 폴더 신뢰를 수락하기 전까지 훅이 실행되지 않는다고 적는다(미실측).
- **훅 입력의 `tool_response.originalFile`은 줄바꿈이 LF로 바뀌어 들어온다**(2026-11-20, 2.1.328, Windows). CRLF 파일을 덮어써도 `originalFile`에는 LF만 있다. 원본의 줄바꿈을 알려면 실행 전에 파일을 직접 읽어야 한다. 근거: 커밋 2f16cb9.
- **에이전트별 경로 제한은 프런트매터 `hooks:`로 가능하다**(공식, 2026-10-15). `PreToolUse` 훅이 `tool_input.file_path`를 검사해 exit 2로 막으면 그 에이전트에만 적용된다. 도입은 보류다. 폴더 신뢰를 수락하기 전에는 에이전트는 돌지만 이 훅만 조용히 건너뛰어진다.
- **도구 목록만으로는 "이 파일은 건드리지 마라"를 강제하지 못한다.** `Write`·`Edit`는 특정 파일로 제한되지 않는다. 파일 소유권은 프롬프트의 문구, team-lead의 사후 감지, PM의 `git diff --numstat`에 의존하는 소프트 제약이다.
- **턴 종료(`Stop`) 훅은 모델을 돌려보낼 수 있다**(공식과 실측, 2026-11-25, `claude -p`와 대화형). 입력에 `last_assistant_message`, `transcript_path`, `stop_hook_active`가 온다. exit 2와 stderr, 또는 `{"decision":"block","reason"}`으로 돌려보낸다. 8번 연속으로 돌려보내면 무시된다. 사용자가 중단했거나 API 오류로 끝난 턴에는 불리지 않고, 알림으로 시작된 턴에는 불린다. 세션 기록 파일은 늦게 쓰일 수 있으므로 "이번 턴에 무엇을 했는가"를 기록 파일로 판정하지 않는다.
- **`PreToolUse` 훅의 차단은 권한 규칙보다 먼저 평가된다**(공식과 실측, 2026-11-25). 훅이 막으면 모델은 훅의 문구를 받는다. 훅의 허용은 `deny` 규칙을 넘지 못한다.
- **플러그인 모듈은 설정 훅 이벤트를 `classic.` 접두어로 받는다**(공식 plugins/mods/events와 실측, 2026-11-25). `classic.Stop`에서 `{ block }`을 돌려주면 모델이 돌려보내진다. 순서는 관리 훅, 모듈, 다른 설정 훅이고, 모듈이 `next` 없이 답하면 그 아래 훅은 돌지 않는다. 훅 자체의 시간 한도는 10초이고 실패와 초과는 건너뛴다. 조직이 Claude Code를 관리하는 환경에서는 사용자가 설치한 플러그인의 `classic.*` 훅이 돌지 않는다.

## 권한 규칙

- **`deny`와 `ask`는 바로 적용되고, `allow`와 `env`는 workspace trust를 수락한 뒤에만 적용된다**(공식 settings, 2026-10-16). 그래서 체크포인트 커밋의 자동 실행(`allow` 3줄)은 신뢰 전에는 승인 프롬프트가 뜬다. 안전 설정은 `allow`에 두지 않는다. 강제 푸시 금지는 `deny`, 승인 게이트는 `ask`에 둔다.
- **`deny`의 `Read`/`Edit` 규칙은 Bash 파일 명령에도 적용된다**(공식 permissions, 2026-10-16). 빌트인 파일 도구뿐 아니라 Claude Code가 인식하는 명령(`cat`, `head`, `tail`, `sed`, `tee`)과 리다이렉션 대상(`> file`, `< file`)을 덮는다. 빈틈은 둘이다: 파일명을 적지 않는 명령(`grep -r pattern .`), 파일을 직접 여는 하위 프로세스(Python·Node 스크립트). `scripts/incidents.py`가 뒤의 것에 해당한다. 모든 프로세스를 막는 수단은 공식 sandbox다("For OS-level enforcement that blocks all processes from accessing a path, enable the sandbox"). 훅은 Claude의 도구 경로만 막는다.
- **경로 패턴은 베어 파일명으로 쓴다**(2026-10-16). `Read(./.env)`는 그 위치 하나만 막는다. "`Read(.env)` and `Read(**/.env)` are equivalent"(깊이 무관)이므로 시크릿 차단은 `Read(**/.env)` 형태로 쓴다.
- **`Write(경로)` 규칙은 조회되지 않는다**(2026-10-16). 파일 권한 검사는 `Edit(경로)`와 `Read(경로)`만 본다. `Write(...)`·`NotebookEdit(...)`·`Glob(...)` 경로 규칙은 "accepts the rule but never consults it, and warns at startup"이다. 쓰기를 막으려면 `Edit(경로)`로 쓴다(그 규칙이 `Write` 도구까지 덮는다). `NotebookEdit`은 `Read` deny로 덮이지 않으므로 `.ipynb`에는 별도 `Edit` 규칙이 필요하다.
- **승인 규칙(`permissions.ask`)에 걸린 편집은 호출마다 승인 창이 뜨고, 승인한 것만 반영된다**(사용자 화면 확인 2026-11-27, 대화형). 그 창에는 "이 세션 동안 허용" 선택지가 없다.

## 환경

- **셸 도구로 줄바꿈을 세면 틀린다**(Windows, Git Bash). `grep -c $'\r'`와 `tr -cd '\r' | wc -c`는 CR을 잘못 세고, `sed -i 's/\r$//'`는 조용히 실패하며, `sed -i` 자체가 파일을 LF로 바꾼다. 줄바꿈을 세야 하면 Python 바이트 모드(`open(p, "rb")`)로 센다. 줄바꿈은 `.gitattributes`가 저장소 안에서 통일하므로 평소에는 세거나 맞출 일이 없다.
- **플러그인의 패널은 좁은 터미널에서 자리를 잡지 못한다**(2026-11-19, 2.1.325). 사용자가 요청하지 않은 패널(`$.ui.open`)은 터미널 폭이 144칸 이상일 때만 놓이고, 그렇지 않으면 `{ isPlaced: false }`가 온다. 화면이 없는 것(`$.session.surfaces()`가 빔)과 다른 상태다. 사용자가 명령으로 연 패널은 폭과 무관하게 놓인다. 근거: 커밋 a71792b.

- **`ask` 규칙의 `Edit(경로)`는 `Edit`·`Write`와 하위 에이전트의 `Edit`를 승인 요청으로 넘기지만, 셸 리다이렉션은 덮지 않는다**(실측 2026-11-27, 2.1.332, `claude -p`, 시험 폴더). 당시 지시 문서였던 파일에 `echo 시험 >>`로 쓰자 `ask` 규칙을 그냥 지나가 파일이 바뀌었고, 같은 명령을 `deny`에 두면 `Permission to use Bash with command … has been denied.`로 막혔다. 공식도 리다이렉션 검사를 "your `Edit` allow and deny rules, protected paths, and the working directories"로 적고 `ask`를 넣지 않는다(permissions, Redirections). 그래서 셸로 지시 문서를 쓰는 길은 `guard` 훅이 막는다.
- **`ask`는 `--allowedTools`·`acceptEdits`·`bypassPermissions`보다 앞선다**(실측 같은 날). 세 가지 어느 것도 `Edit`·`Write`의 승인 요청을 없애지 못했다. 공식: "Claude Code doesn't auto-approve … Tools matched by an explicit ask rule"(permission-modes), "a matching ask rule prompts even when a more specific allow rule also matches"(permissions).
- **화면이 없는 실행에서 `ask`는 거부로 끝난다**(실측 같은 날, `-p`). 문구: `Claude requested permissions to write to <경로>, but you haven't granted it yet.` 쓰려면 사람이 답할 수 있는 세션이어야 한다.
- **Windows에 Git Bash가 있으면 `Bash`에 `deny` 규칙이 하나라도 있을 때 PowerShell 도구가 경고 없이 꺼진다. `CLAUDE_CODE_USE_POWERSHELL_TOOL=1`이나 범위를 정한 `PowerShell(...)` 규칙이 있으면 켜진다**(공식 tools-reference, 2026-12-06 확인. 실측 2.1.332: 하네스 설치본에서 기본으로는 없었고 이 변수를 주자 켜졌다). 하네스의 `deny`에는 `Bash(git push --force:*)`가 있다. **`Bash` 권한 규칙은 PowerShell 도구를 막지 않는다**(공식 tools-reference: "a `Bash` rule doesn't restrict the PowerShell tool"). PowerShell 도구가 켜지면 git 승인 규칙과 강제 푸시 거부가 그쪽에는 없다. `guard`·`tool-failure` 훅은 PowerShell 도구에도 연결돼 있다. 지시 문서나 훅 코드의 이름이 든 명령은 읽기 명령만 통과하고, 지우기 명령은 승인 창으로 간다.

## 공식 문서 인용의 검증 방법

- **받은 길이와 읽은 범위를 함께 적는다.** `WebFetch`는 긴 페이지를 자른다(한도 100,000자, sub-agents 페이지는 그보다 길다). 잘렸다는 사실과 `offset`은 결과에 표시된다.
- **"있음"은 한 군데서 확인되면 참이지만 "없음"은 전부를 봐야 참이다.**
- **두 세션이 같은 도구를 쓰면 독립 검증이 아니다.** 같은 곳에서 잘리면 일치가 오히려 확신을 키운다.
- **받아 둔 수신본을 뒤에 나온 주장에 다시 질의한다.** 수신본은 파일로 남으므로 `grep`으로 다시 물을 수 있다.
- **상대의 동의는 증거가 아니다.** 확정으로 적는 것은 서로 다른 수단으로 확인한 것뿐이고, 같은 수단이면 한쪽의 확인으로 센다.

## 미실측

- 여러 스킬을 `skills:`에 쓰는 표기.
- `CLAUDE_CODE_FORK_SUBAGENT=0`.
- sandbox(써 본 적 없음).
- 무효 설정의 시작 경고(`Write(경로)` 규칙 등). 문서 근거만 있다.
- 대화형 세션에서 신뢰 수락 전 훅의 실행 여부, 프런트매터 `hooks:`.
- 조직이 관리하는 환경에서의 플러그인 훅. 문서 근거만 있다.
