---
name: claude-code-facts
description: Claude Code 동작에 대한 실측·공식 문서 확인 기록. 커스텀 에이전트 호출 경로(네이티브·우회·@ 멘션)와 프런트매터(tools·model·skills·hooks) 적용 여부, 중첩 호출, fork mode, 백그라운드 도구 목록, workspace trust, 권한 규칙(deny·ask·allow·경로 패턴), 공식 문서 인용 검증법, 미측정 항목. 에이전트 호출 방식이나 settings.json·훅을 정하거나 바꿀 때, 그리고 예상과 다르게 동작할 때 사용한다.
---

# Claude Code 동작 실측 기록

규칙이 아니라 근거 자료다. 각 항목은 실측이나 공식 문서 확인으로 얻은 것이고, 항목 안의 날짜는 확인한 날이다.

훅·플러그인·설정을 만들게 시킬 때 지시서에 Claude Code의 동작을 전제로 적는다면, 여기에 있는 것만 사실로 적고 나머지는 "미실측"이라고 적는다. 새로 잰 것은 여기에 더한다. 잴 때는 결과가 갈리는 입력을 쓴다.

## 알려진 한계

- **커스텀 에이전트 호출법은 환경에 따라 다르다 — 세션마다 실제 목록을 확인한다.**
  todo-cli 시험 운행에서는 `subagent_type: "general-purpose"` + "tester.md 정의를 그대로 따르라"는
  프롬프트 우회 방식으로 위임이 성공했고, 당시엔 커스텀 타입이 네이티브로
  뜨지 않았다. 반면 2026-10-08 스모크 운행 세션에서는 `.claude/agents/*.md`의 이름(spec-writer,
  team-lead, tester)이 Agent 도구의 `subagent_type`으로 **그대로 노출됐다**.
  같은 날 이 하네스 폴더에서 열린 세션에는 다시 안 떴다. 즉 버전·실행 위치에 따라 갈린다.
  - **네이티브 타입이 보이면 그걸 쓴다**(정의 파일의 `tools:`·`model:`이 적용될 가능성이 있는 유일한 경로).
  - **안 보이면 우회 방식을 쓴다. 이때 정의 파일의 `tools:`는 적용되지 않는다 — 2026-10-16
    실측으로 확정됐다**(추정 아님). `tools: Read`만 둔 임시 정의를 우회 경로로 불러 `Write`를
    시도시키자 **파일이 생성됐고 권한 프롬프트도 오류도 없었으며**, 탐침에게 주어진 도구 목록에
    `Write`·`Edit`·`Bash`가 그대로 있었다(탐침이 정의 파일 `Read`와 `Write`를 같은 턴에 병렬
    호출해, "정의를 읽고 판단한 뒤 복종했을" 가능성이 구조적으로 배제된다). `model:`이 무시되는
    것은 이미 확인돼 있었으므로 **우회 경로의 프런트매터는 프롬프트 텍스트로만 취급된다**고 본다.
    따라서 우회 경로에서 "도구를 빼서 막는다"는 것은 **기술적 강제가 아니라 소프트 제약**이며
    (team-lead에서 `Agent`를 뺀 것도 이 경로에서는 프롬프트 수준의 금지다), 기술적 강제가
    필요하면 `permissions.deny`를 쓴다. 측정 범위는 `tools:` 하나이고 `skills:`·`hooks:`로
    일반화하지 않는다 — 다만 정황은 같은 방향이다.
  - **우회가 유일한 길은 아니다 — `@` 멘션은 네이티브 경로다**(2026-10-16, 공식 문서). 공식은
    명시적 호출을 세 패턴으로 적는다: 자연어로 이름을 부르기(Claude가 위임 여부를 판단),
    **`@` 멘션("guarantees the subagent runs for one task")**, `--agent`/`agent` 설정으로 세션
    전체를 그 에이전트로 돌리기. 프런트매터 훅도 "Agent 도구 **또는 `@` 멘션**"에서 발화하므로,
    **`@` 멘션 경로에서는 정의 파일의 프런트매터가 적용된다.** 한계는 이것이 프롬프트에 쓰는
    **사용자 행동**이라는 점이다 — PM이 스스로 쓸 수 없으므로 자동 조율을 대체하지 못한다.
    그래서 `tools:`·`skills:`·`hooks:`가 **반드시 적용돼야 하는 단계**(예: B1 훅으로 소유권을
    강제하는 디스패치)는 PM이 사용자에게 `@` 멘션 호출을 요청하는 선택지가 있다.
  - **미노출의 원인에서 workspace trust는 배제됐다**(2026-10-16). 공식 문서는 "Until you trust
    the folder, **the subagent still runs**, but Claude Code skips its frontmatter hooks"라고
    적는다 — trust는 **훅의 실행만** 가르고 에이전트의 가용성은 가르지 않는다. 원인은 버전·실행
    표면 쪽이며 아직 미확인이다. **같은 가설로 다시 시간을 쓰지 않도록 배제 사실을 남긴다.**
- **중첩 호출(서브에이전트가 띄운 서브에이전트)은 포그라운드 대기가 보장되지 않는다.**
  team-lead 안에서 tester를 `run_in_background: false`로 호출하면 **비동기로 전환된다**(2026-10-08
  스모크 운행에서 확인). 그 뒤가 환경·운에 따라 갈린다 — PJT4에서는 team-lead가 판정이 빈 채로
  반환해 PM이 3번 호출해야 했고, 2026-10-08 운행에서는 완료 알림을 받아 team-lead가 **판정까지
  마쳤다**(1회 호출로 종료). 즉 "불가능"이 아니라 **믿을 수 없다**가 정확한 서술이다. 여기에
  Claude Code의 중첩 호출 지원이 버전마다 바뀌어 왔고(한때 열렸다가 다시 기본 차단), 공식 안내도
  "중첩 위임이 필요하면 메인 대화에서 연달아 호출하라"이며, 다른 공개 하네스도 조율·검증을 최상위
  세션에 맡기고 계층 위임을 2단계 이내로 제한한다. **그래서 이 하네스는 에이전트가 다른 에이전트를
  부르는 구조를 전제하지 않는다** — 모든 호출은 PM(최상위 세션)에서 나가고, 에이전트가 다른
  에이전트의 결과가 필요하면 PM이 연달아 호출해 전달한다. **PM → tester를 포그라운드로 호출하면
  같은 턴 안에서 보고가 돌아오는 것은 2026-10-08에 확인했다**(PM이 직접 호출, F1~F4 검증) — 단
  아래 fork mode 항목의 한정이 붙는다.
  - **2026-10-16 재해석(세 줄로 분리해 적는다)**: 〈**관측**: team-lead 안에서
    `run_in_background: false`를 넣어도 비동기로 전환됐다 — 사실〉 / 〈**당시 진단**: 중첩 호출의
    한계로 보았다 — **확정 아님**〉 / 〈**재해석**: fork mode가 켜진 세션에서는 그 파라미터가
    **제거**되므로 중첩 여부와 무관하게 같은 결과가 난다. 그 세션이 어느 상태였는지는 사후 확인
    불가〉. **결정(tester 호출자 = PM)은 유지한다** — 근거 하나가 흔들려도 공개 관행의 최상위
    조율과 실사용 경험이 남는다. 원인을 fork mode로 **교체해 단정하지 않는다.**
- **fork mode가 포그라운드/백그라운드를 가른다 (공식 문서, 2026-10-16 — 인용은 2026-11-02 r1 F3로 현재 페이지 문장으로 교체).**
  현재 공식 sub-agents 문서(2026-11-02 curl 원문 116,225B, 작성자·검토자 두 세션이 각각 받음)는 이렇게 적는다:
  "**Interactive terminal session, VS Code, and desktop app sessions on your machine**: to let Claude wait
  for a subagent, turn off fork mode, which is on by default." / "**Fork mode is on by default from Claude
  Code v2.1.302, and in an interactive terminal session from v2.1.232.**" / "**`claude -p` and the Agent
  SDK**: the spawning subagent waits while fork mode is on. If you turn fork mode off, nested subagents start
  in the background instead." 2026-10-16에 인용했던 "removes the Agent tool's `run_in_background` parameter"와
  "leaves it off by default in non-interactive mode with `-p`"는 **현재 페이지에 없다**(전문 grep 0건, 두 세션).
  즉 v2.1.302부터는 `-p`·SDK도 fork mode 기본 ON이고, 그쪽에서는 "Claude can wait, on its own judgment or when
  you ask"다 — 10-20에 "미확정"으로 남긴 범위 질문의 답이다.
  - **관측 방법(공식 문구 없음 — 관측, 10-20·11-02 두 세션에서 성립)**: Agent 도구에 `run_in_background`
    파라미터가 **있으면 꺼진 것**, 없으면 켜진 것. 세션 시작 때 한 번 보면 그 세션의 조율 전제를 알 수 있다.
  - **레버는 `CLAUDE_CODE_FORK_SUBAGENT=0`이다**("`0` turns fork mode off in every kind of
    session"). **미실측이며 설정에 넣지 않는다** — `env` 값은 `allow`와 같은 workspace trust
    조건에 걸리고(아래 trust 항목), 이 하네스는 "넣었는데 조용히 안 걸린" 실패를 이미 두 종류 안다.
  - **`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`은 이 하네스에 부적합한 레버다.** 모든 서브에이전트를
    포그라운드로 돌려 **병렬 실행을 직렬화**한다(PJT5는 구현·문서 작업을 병렬로 돌려 시간을 줄였다).
    우리가 원하는 것은 "전부 포그라운드"가 아니라 "필요할 때 포그라운드를 요청할 수 있는 것"이다.
  - **함정**: `Agent(fork)` deny로는 해결되지 않는다 — "To keep fork mode on but stop Claude from
    spawning forks, deny the `fork` subagent type with an `Agent(fork)` rule. **Claude Code still
    runs the subagents Claude spawns in the background.**" fork를 막는 것과 포그라운드를 얻는 것은
    다른 문제다.
  - **파생**: fork mode가 켜진 세션에서는 아래 ["백그라운드 실행은 도구 목록을 한 번 더 거른다"](#알려진-한계)가
    **예외가 아니라 상시 조건**이다.
- **"이 파일은 건드리지 마라" 류 경계는 도구 목록만으로는 강제되지 않는다 — 프롬프트상의 소프트 제약이다.** 예: team-lead의 Write/Edit, tester의 Write는 도구 자체가 특정 파일/범위로 제한되지 않으므로, 실제로는 시스템 프롬프트의 "Does NOT" 문구에 의존함. (파일 소유권 원칙도 마찬가지로 소프트 제약 — team-lead의 사후 감지와 PM의 `git diff --numstat` 검증에 의존한다.) **단, 2026-10-15 조사에서 기술적 강제 경로가 확인됐다**: 서브에이전트 프런트매터의 `hooks:` 필드에 `PreToolUse` 훅(`matcher: "Edit|Write"`)을 걸어 `tool_input.file_path`를 검사하고 exit code 2로 차단하면, **그 에이전트에만 적용되는 진짜 경로 제한**이 된다. 도입은 보류이며 근거·함정은 `DESIGN_NOTES.md` 백로그에 있다(프로젝트 레벨 `.claude/agents/` 파일의 프런트매터 훅은 그 폴더의 workspace trust를 수락해야 실행되고, 수락 전에는 에이전트는 돌지만 **훅만 조용히 건너뛰어진다** — 걸어둔 줄 알았는데 안 걸린 상태가 가능하다).
- **프런트매터의 `tools:`는 네이티브 경로에서 실제로 강제된다 (2026-10-15 실측).** 이 날 세션에서 커스텀 `subagent_type`이 네이티브로 노출됐고, `tools:`에 Edit가 없던 tech-spec-writer가 Edit 호출 시 `No such tool available: Edit`를 받아 파일을 수정하지 못했다. 위에서 "측정하지 않았다"고 남겨둔 항목이 이로써 풀렸다 — **네이티브 경로에서는 `tools:`가 효력을 갖는다**(우회 경로에서는 적용되지 않는다 — 위 "커스텀 에이전트 호출법" 항목).
- **백그라운드 실행은 도구 목록을 한 번 더 거른다 (공식 문서 확인, 2026-10-15).** 백그라운드 서브에이전트는 MCP 도구는 전부 유지하되 빌트인은 `Read`, `Grep`, `Glob`, `LSP`, `Bash`, `PowerShell`, `Edit`, `Write`, `NotebookEdit`, `WebFetch`, `WebSearch`, `TodoWrite`, `Skill`, `ToolSearch`, `EnterWorktree`, `ExitWorktree`, `Monitor`, `TaskStop`, `SendMessage`, `Artifact`(+보고용 `SubagentHandback`)만 남고 **나머지는 `tools:`에 적어도 제거된다 — 같은 정의가 포그라운드와 백그라운드에서 다른 도구로 풀린다.** Edit·Write는 둘 다 살아남으므로 문서 작업에는 영향이 없다. 반면 `AskUserQuestion`·`Agent`·`ListAgents`는 빠지므로 "서브에이전트는 사용자에게 직접 못 묻는다"는 전제가 백그라운드에서 특히 사실이다.
- **쓰는 프런트매터 필드**: `omitClaudeMd`(에이전트 6개 전부), `skills`(tester의 `baseline-handoff`만). **아직 쓰지 않는 필드**: `disallowedTools`(허용목록을 다시 쓰지 않고 특정 도구만 제거. 둘 다 설정하면 `disallowedTools`가 먼저 적용된 뒤 `tools`가 해석된다), `permissionMode`, `maxTurns`, `isolation: worktree`, `memory`, `hooks`, `background`(그 에이전트를 백그라운드에 고정), `effort`, `autoCompactWindow`, `mcpServers`, `model: inherit`. 필요해질 때 검토한다. **`skills:`는 "full content of any skill named in the agent's `skills` field"가 주입되므로**(공식), 스킬을 전부 프리로드하면 상시 컨텍스트가 그만큼 늘어 스킬 도입 목적과 역행한다 — **선택적으로만** 쓴다.
- **`allow`와 `env`는 workspace trust 수락 후에만 적용된다 (공식 settings, 2026-10-16).**
  "`permissions.allow` rules… and most `env` values apply only after each teammate trusts the
  folder… **`deny` and `ask` rules apply right away**." 따라서 이 하네스의 **체크포인트 커밋
  자동 실행(`allow` 3줄)은 trust 전에는 승인 프롬프트가 뜨는 상태**이며, "승인 없이 돌아간다"는
  설계 전제는 조건부다. 프런트매터 훅도 같은 조건이다("…the subagent still runs, but Claude Code
  skips its frontmatter hooks"). **안전 설정을 `allow`에 두지 않는 이유**이기도 하다 — 환경에 따라
  동작이 갈리는 안전장치는 안전장치가 아니므로, 강제 푸시 금지는 `deny`, 승인 게이트는 `ask`에 둔다.
- **공식 문서 인용의 검증 방법** (2026-10-16 신설 — 두 PM 세션이 **같은 방식으로** 오판한 뒤 만든
  규칙이다. 공식 `debugger` 예시의 `tools` 필드를 "없다"고 결론냈고, 양쪽 합의까지 통과해
  `CHANGELOG`에 틀린 정정을 넣기 직전이었다):
  - ① **`WebFetch`는 긴 페이지를 자른다**(sub-agents는 110,964자, 한도 100,000자). 수신 시
    **전체 길이와 읽은 범위를 함께 적는다.** 잘렸다는 사실과 `offset`은 결과에 표시된다.
  - ② **"있음"은 한 군데서 확인되면 참이지만 "없음"은 전수를 봐야 참이다.** 이번에 틀린 결론은
    전부 "없음"이었다.
  - ③ **두 세션이 같은 도구를 쓰면 독립 검증이 아니다.** 같은 절단점을 공유하면 **일치가 오히려
    확신을 키운다.**
  - ④ **이미 받아둔 수신본을 뒤에 나온 주장에 다시 질의한다.** 한쪽의 실패는 잘림이 아니었다 —
    뒷부분을 이미 받아 파일로 갖고 있으면서 다른 질문만 했다. 수신본은 파일로 남으므로 `grep`으로
    재질의할 수 있다.
  - ⑤ **상대의 동의는 증거가 아니다.** "불확실"로 분류한 항목을 상대의 동의만으로 "확정"으로
    올리지 않는다. 확정으로 적는 것은 **서로 다른 수단으로 확인한 것**뿐이며, 같은 수단이면
    한쪽의 확인으로 센다.
- **미측정 항목과 측정 설계** (2026-10-16 정리):
  - ~~우회 경로에서 `tools:`가 적용되는가~~ — **2026-10-16 측정으로 해소**(적용되지 않는다).
    세 릴리스째 열려 있던 항목이다. 측정 결과와 설계는 위 ["커스텀 에이전트 호출법"](#알려진-한계) 항목에 있다.
    `skills:`·`hooks:`는 **같은 경로에서 따로 측정하지 않았다** — 정황은 같은 방향이므로
    `skills:` 프리로드는 **네이티브 또는 `@` 멘션 경로에서만 유효하다고 보고 쓴다.**
  - **`PreToolUse` + `matcher: "Edit|Write"` + `tool_input.file_path` 차단**(B1의 전제) — 공식
    예시는 Bash matcher + `.tool_input.command`뿐이다. **합리적 유추이나 미검증**이므로 B1 도입
    전에 1회 실측한다.
  - **위 항목 실측 완료(2026-11-18, Claude Code 2.1.327, Windows, `claude -p --model sonnet`, 임시 폴더의 프로젝트 `.claude/settings.json` 훅)** — 전부 성립한다. ① `PreToolUse` + `matcher: "Edit|Write"`: 훅 stdin JSON에 `tool_name`과 `tool_input.file_path`(절대 경로, 역슬래시)가 오고, exit 2면 파일이 만들어지지 않으며 stderr가 모델에게 그대로 전달된다. ② `PostToolUse` + 같은 matcher: 쓰기 직후 훅이 파일을 CRLF로 바꿔도 뒤따르는 `Edit`가 정상 동작하고 CRLF가 유지된다(`Write`는 LF로 쓴다 — 훅 전 LF 2줄 관측). ③ 하위 에이전트 호출의 도구 이름은 **`Agent`**이고 `tool_input` 키는 `description`·`prompt`·`subagent_type`(·`run_in_background`)이다. `matcher: "Agent"` 훅에서 `prompt` 본문을 검사해 exit 2로 디스패치를 막을 수 있다. ④ **하위 에이전트가 쓰는 파일에도 같은 훅이 걸린다**(`general-purpose` 서브에이전트의 `Write`가 ①로 차단되고 ②로 CRLF가 됐다). **함정 둘**: (가) Windows에서 훅 스크립트가 `json.load(sys.stdin)`으로 읽으면 한글이 깨져 한글 문자열 비교가 전부 실패한다 — `sys.stdin.buffer.read().decode("utf-8")`로 읽고 stderr도 UTF-8로 맞춘다(첫 실측에서 이 때문에 정상 프롬프트가 차단됐다). (나) `~/.claude/` 아래 경로는 "sensitive file"이라 `-p`에서 `--allowedTools`를 줘도 쓰기가 거절된다 — 실측 폴더는 그 밖에 둔다. 같은 날 추가 관측: trust를 수락하지 않은 새 폴더의 `claude -p`에서 `permissions.allow`는 무시된다는 경고가 떴지만 **프로젝트 `settings.json`의 훅은 실행됐다**(`md-guard` 차단, `eol` 변환 둘 다). 이것은 `-p`에서의 관측이다. 공식 문서는 대화형 세션에서는 폴더 신뢰를 수락하기 전까지 훅이 실행되지 않는다고 적는다(미실측). 범위 밖(미실측): 대화형 세션, 프런트매터 `hooks:`.
  - **`CLAUDE_CODE_FORK_SUBAGENT=0`** — 미실측. **sandbox** — 미경험(문서에 적는 것과 도입은 분리).
  - **무효 설정 시작 경고**(`Write(경로)` 규칙 등) — 문서 근거만 있고 관찰하지 않았다(`claude doctor`).
  - **압축 뒤 에이전트 재개** — 미실측. 압축하면 PM의 목록에서 하위 에이전트의 ID와 이름이 사라진다(2회 관측). 공식 문서는 기록 파일에 남은 ID로 `SendMessage`를 보내면 재개된다고 적는다. 대처는 `pm-session` 스킬에 있다.

## 권한 규칙

- **권한 `deny`는 산문 금지보다 훨씬 강하다 — 다만 완전하지 않다**(2026-10-16 정정).
  `permissions.deny`의 `Read`/`Edit` 규칙은 빌트인 파일 도구뿐 아니라 **Claude Code가 인식하는
  Bash 파일 명령**(`cat`, `head`, `tail`, `sed`, `tee`)과 **리다이렉션 대상**(`> file`, `< file`)
  에도 적용된다. 따라서 "`Read(./env.js)`를 막아도 `Bash(cat env.js)`는 다른 경로"라고 쓴 이전
  서술은 **틀렸다**(공식 permissions 문서로 확인). 남는 빈틈은 둘이다: ① 파일명을 적지 않는
  명령(`grep -r pattern .`) ② 파일을 직접 여는 하위 프로세스(Python·Node 스크립트). **이 하네스의
  INCIDENTS append(`scripts/incidents.py`)가 ②에 해당한다** — 우리 운영 방식이 그 빈틈을 통과한다.
  그래도 "프롬프트에 금지라고 쓰는 것"보다는 훨씬 낫다 — PJT5에서 PM은 **13개 에이전트 전부에
  시크릿 파일 금지를 타이핑했고 기술적 강제는 0이었다.** 모든 프로세스를 막는 수단은 훅이 아니라
  **공식 sandbox**다("For OS-level enforcement that blocks all processes from accessing a path,
  enable the sandbox"). `DESIGN_NOTES.md` B1의 `PreToolUse` 훅은 **Claude의 도구 경로만** 막는
  중간 수단이다.
- **경로 패턴은 베어 파일명으로 쓴다**(2026-10-16). `Read(./.env)`는 **그 위치 하나**만 막는다.
  공식 permissions는 "`Read(.env)` and `Read(**/.env)` are equivalent"(gitignore 의미, 깊이 무관)
  라고 명시하므로, 시크릿 차단은 `Read(**/.env)`·`Read(**/env.js)` 형태로 쓴다. PJT5에서
  `Read(./env.js)` 하나로 막아둔 사이 실물 `env.js`는 `dist/`와 `.scratch/` 아래에 10벌 있었다.
- **`Write(경로)` 규칙은 조회되지 않는다**(2026-10-16). 파일 권한 검사는 `Edit(경로)`와
  `Read(경로)`만 본다 — `Write(...)`·`NotebookEdit(...)`·`Glob(...)` 경로 규칙은 "accepts the rule
  but never consults it, and warns at startup"이다. 쓰기를 막으려면 `Edit(경로)`로 쓴다(그 규칙이
  Write 도구까지 덮는다). `.ipynb`를 다루게 되면 `NotebookEdit`은 Read deny로 덮이지 않으므로
  별도 `Edit` 규칙이 필요하다.
- **셸 도구로 줄바꿈을 세면 틀린다 (Windows, Git Bash).** `grep -c $'\r'`와 `tr -cd '\r' | wc -c`는 CR을 잘못 세고, `sed -i 's/\r$//'`는 조용히 실패하며, `sed -i` 자체가 파일을 LF로 바꾼다. 줄바꿈을 세야 하면 Python 바이트 모드(`open(p, "rb")`)로 센다. 다만 줄바꿈은 `.gitattributes`가 저장소 안에서 통일하므로 평소에는 세거나 맞출 일이 없다.
- **플러그인의 패널은 좁은 터미널에서 자리를 잡지 못한다 (2026-11-19, 2.1.325).** 사용자가 요청하지 않은 패널(`$.ui.open`)은 터미널 폭이 144칸 이상일 때만 놓이고, 그렇지 않으면 `{ isPlaced: false }`가 온다. 화면이 없는 것(`$.session.surfaces()`가 빔)과 다른 상태다. 사용자가 명령으로 연 패널은 폭과 무관하게 놓인다. 근거: `INCIDENTS.md` #1.
- **훅 입력의 `tool_response.originalFile`은 줄바꿈이 LF로 바뀌어 들어온다 (2026-11-20, 2.1.328, Windows).** CRLF 파일을 덮어써도 `originalFile`에는 LF만 있다. 원본의 줄바꿈을 알려면 실행 전에 파일을 직접 읽어야 한다. LF 파일로만 재면 이 차이가 드러나지 않는다 — 결과가 갈리는 입력으로 잰다. 근거: `INCIDENTS.md` #2.
