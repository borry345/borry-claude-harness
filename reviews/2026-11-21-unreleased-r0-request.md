# 릴리스 교차검증 요청 — `[Unreleased]` 전체(태그 `v0.2.3` 이후 커밋 12개)

**작성**: 변경을 만든 쪽(agentview 기획 세션의 PM).
**성격**: 4문서(검토 → 응답 → 적용 단위 개정안 → 서명) 바깥의 요청서다. 검토자는 이 문서를 읽고
`reviews/2026-11-21-unreleased-r1-review.md`를 쓴다. 절차와 상한은 `release-review` 스킬에 있다.

## 0. 이번 검토가 다른 점

2026-11-18에 요청서(r0)를 냈고 그에 대한 r1 검토가 나왔다. 사용자는 그 왕복(r2·r3)을 이어 가지 않고, r1 뒤에 쌓인 변경까지 포함해
**새 검토를 처음부터 받기로** 정했다. 그러므로 검토자는 지난 r1을 근거로 삼지 말고 현재 상태를 직접 봐 달라.
지난 r1이 짚은 "수정 필요" 5건은 `5bc7adb`에서 고쳤고, "확인 권장"은 이후 커밋들에서 처리했다.

이번 묶음은 지시 문서를 줄이는 데서 한 걸음 더 나갔다. 훅이 강제할 수 있는 규칙은 훅에만 두고, 기록 파일의 역할을 하나씩으로
나눴고, 지시 문서의 수정에 사용자 승인 창구(플러그인)를 세웠다. 가장 무거운 질문은 **"옮기다 사라진 규칙이 있는가"와
"기록 파일의 역할이 정말 겹치지 않는가"**다. 전부 **미시험**이다 — 이 상태의 하네스로 프로젝트를 운행한 적이 없다.

## 1. 근거 표

날짜와 사실은 `CHANGELOG.md`의 `[Unreleased]`에 적힌 것만 썼다. `release-review` 스킬의 새 규칙은 근거를 `INCIDENTS.md`에서
원인이 확인된 사고로 정하지만, 이번 변경의 근거는 사고 기록이 아니라 **사용자 지시와 r1 지적**이다. 이 요청서는 그 규칙을 지키지 못한다.
그래서 근거 열에는 "사용자 지시(날짜)" 또는 "r1 지적"을 적었다.

| # | 교훈 | 근거 | 바꾸는 것 | 안 바꾸면 반복되는 일 | 담는 곳 |
|---|---|---|---|---|---|
| 1 | 매 세션 읽는 문서가 크면 읽어도 문제, 안 읽어도 문제다. 찾을 수 있는 정보와 중복은 빼고 찾을 수 없는 것만 남긴다 | 사용자 지시(2026-11-18) | 필수 읽기 4개를 825줄에서 지금 197줄로(`ORCHESTRATION.md` 91, `CODING_GUIDE.md` 48 등). 절차는 스킬로 이동 | 중요한 줄이 묻히고 다시 불어남 | 규칙 축소 + 스킬 + 린트 |
| 2 | 줄 수를 맞추는 것이 아니라 무엇을 더하고 지우고 고칠지의 판단이 핵심이다 | 사용자 지시(2026-11-19) | `ORCHESTRATION.md` 지시 문서 작성 기준, 사라진 문장 복원(r1 지적) | 줄이다가 필요한 규칙까지 지움 | 규칙 + 메모 |
| 3 | 훅이 강제하는 규칙은 훅에만 둔다. 막힐 때의 메시지가 규칙을 설명한다 | 사용자 지시(2026-11-20) | `ORCHESTRATION.md`·`tester.md`·`team-lead.md`·스킬에서 같은 내용의 문장 삭제, 훅 5가지 추가 | 문서와 훅이 어긋나고 문장이 이중으로 남음 | 훅 |
| 4 | 기록 파일은 역할을 하나씩 갖는다 — 사고는 `INCIDENTS.md`, 결정은 `DECISIONS.md`, 진행 상태는 `open-items`, 호출·비용은 `logs/` | 사용자 지시(2026-11-20) | 실행 일지를 사고 기록으로 좁히고 이름을 `INCIDENTS.md`로 바꿈(스킬 `incidents`, `scripts/incidents.py`). 옛 `RUN_LOG.md`는 남기되 읽기를 막음. 문장 14곳 | PM이 실행 일지를 길게 쓰는 토큰 낭비, 문서끼리 내용 겹침 | 규칙 + 스킬 |
| 5 | 사용자가 PM의 진행 상황을 한눈에 보지 못하고, 결정이 답 없이 넘어간다 | 사용자 지시(2026-11-19) | 플러그인 `open-items`(진행 상태 패널) | 결정 대기가 묻히고 본래 작업으로 돌아오지 못함 | 플러그인 |
| 6 | 지시 문서의 수정은 사용자 승인을 거쳐야 한다 | 사용자 지시(2026-11-19). r1 수정 때 PM이 규칙 두 줄을 먼저 고치고 나서 보였다 | 플러그인 `doc-gate` + 훅 `guard` + `permissions.deny`의 `Edit(...)` 일곱 줄 | 승인 없이 규칙 문장이 바뀜 | 플러그인 + 훅 + 권한 |
| 7 | 하위 에이전트는 PM용 문서를 읽지 못해야 한다. `CLAUDE.md`를 받으므로 "필수 선행 읽기"를 따라 열 수 있다 | 사용자 지시(2026-11-21)와 실측 | 훅 `guard`가 `INCIDENTS.md`·`HANDOFF.md`·`ORCHESTRATION.md` 읽기 차단. 옛 `RUN_LOG.md`는 PM도 차단 | 하위 에이전트가 PM용 문서를 열어 맥락이 오염됨 | 훅 |
| 8 | 같은 호출이 반복 실패하거나 같은 대상에 에이전트를 계속 부르는 것을 드러낸다 | 사용자 지시(2026-11-20) | 훅 `tool-failure`, `agent-done`, `agent-stop`, `agent-notify`, `logs/dispatch.tsv` | 폭주를 사람이 알아채야 함 | 훅 |
| 9 | 줄바꿈은 훅으로 되돌리지 않고 `.gitattributes`로 저장소 안에서 통일한다. 훅이 조용히 꺼지면 안 된다 | r1 지적, `INCIDENTS.md` #2, 사용자 지시(2026-11-21) | `.gitattributes` 추가, 줄바꿈 훅(`eol`)과 `eol-audit` 스킬 삭제, 플러그인 미설치 경고, 훅 연결·문법 린트 | 줄바꿈 훅이 다시 사고를 내거나, 꺼진 줄 모르고 운행함 | 저장소 설정 + 린트 |
| 10 | 줄이면서 사라진 문장과 위치가 바뀐 참조는 바로잡아야 한다 | r1 지적 | 문장 복원 3곳, 낡은 참조 11곳과 `RUN_LOG.md` 옛 역할 문장 6곳 수정 | 규칙이 없어지거나 없는 절을 가리킴 | 규칙 + 스킬 |
| 11 | 고치기 전에 후보와 근거 표를 사용자에게 먼저 보인다 | 사용자 요구(2026-11-02) | `release-review` 스킬 "고치기 전에" 절 | 후보를 검토 없이 고치고, 근거가 기억에 의존함 | 스킬 |

## 2. 검토 대상

기준은 태그 `v0.2.3`이고, 범위는 `849a5e8`부터 `HEAD`까지다. 푸시하지 않았다.
`git diff v0.2.3..HEAD`로 본다(파일 약 50개). 변경 요약은 `CHANGELOG.md`의 `[Unreleased]` 전체다.
구성은 `.claude/settings.json`(훅 이벤트 다섯 가지, 모드 일곱 개), `scripts/`(훅·린트·`incidents.py`·설치 스크립트), `plugins/open-items`,
`plugins/doc-gate`, `.claude-plugin/marketplace.json`, `.claude/skills/`(12개), `.claude/agents/`(6개), 지시 문서, `README.md`다.
`permissions.deny`의 `Edit(...)` 일곱 줄(`CLAUDE.md`, `HANDOFF.md`, `ORCHESTRATION.md`, `CODING_GUIDE.md`, `.claude/settings.json`,
`.claude/agents/**`, `.claude/skills/**`)은 이 요청서와 같은 커밋에 들어 있다. 이 규칙이 켜진 폴더에서는 `doc-gate` 플러그인이 없으면 에이전트가 지시 문서를 고칠 길이 없다.
지난 r1 검토는 `reviews/2026-11-18-unreleased-r1-review.md`에 닫힌 기록으로 두었다.

## 3. 검토자가 봐 주었으면 하는 것

- **A. 공식 문서와의 일치.** 훅 이벤트 이름과 입력 필드(`PostToolUseFailure`, `SubagentStop`, `agent_id`, `tool_response.type` 등),
  `permissions.deny`의 `Edit(경로)`가 어디까지 막는지, 플러그인 구조(`plugin.json`, `hooks/hooks.json`, 마켓플레이스 파일)에 대한 문서 속 주장.
- **B. 기록 파일의 역할.** `open-items` / `DECISIONS.md` / `INCIDENTS.md` / `logs/` / `HANDOFF.md`가 정말 겹치지 않는가.
  어느 파일에도 속하지 않게 된 정보가 있는가.
- **C. 훅으로 옮긴 규칙.** 문서에서 훅으로 옮긴 규칙 가운데 옮기다 사라진 것이 있는가. 훅의 차단·알림 메시지가 그 규칙을 실제로 말하는가.
- **D. 필요성·비례성.** 1절의 각 행에 대해 근거가 실재하고 교훈을 뒷받침하는가, 이미 있는 규칙과 겹치는가, 담는 곳이 맞는가.
  판정은 "근거 충분 / 약함 / 없음"까지다. 근거가 사용자 지시인 행은 그 지시를 정책으로 받아들일지는 사용자가 정하므로 판정하지 않아도 된다.
- **E. 설치와 안내.** `scripts/install-into-project.sh`와 `README.md`가 실제 파일 구성(스크립트, 플러그인, 스킬 12개, 훅 표, 권한 표)과 맞는가.

## 4. 작성자가 이미 아는 약점 (다시 찾을 필요 없음)

- 전부 미시험이다. 이 상태의 하네스로 프로젝트를 한 번도 운행하지 않았다.
- 훅의 동작은 대부분 `claude -p`에서 쟀다. 대화형 세션에서의 동작은 일부만 확인했다. 실측 환경은 Claude Code 2.1.327~2.1.328, Windows다.
- `guard`의 셸 판정은 명령을 따옴표와 heredoc을 지켜 나눈 뒤, 명령마다 그 파일로 무엇을 하는지를 본다(2026-11-24). 내용을 내놓지 않는 명령과 하네스의 점검 도구는 통과시키고, 글만으로 판단할 수 없는 것(문서 이름이 든 `python -c`·heredoc, 임의의 스크립트 경로)은 그대로 막는다. 실제 호출 1,972개를 다시 넣은 결과 정당한 차단은 PM 49건 전부, 하위 에이전트 116건 중 115건이 유지됐고(빠진 1건은 문서 이름이 검색 패턴에만 있던 것), 잘못된 차단은 PM 60 → 40건, 하위 에이전트 131 → 57건으로 줄었다. 남은 것은 대부분 판단할 수 없어 막는 경우다. 참·거짓 분류는 하위 에이전트 하나가 명령문을 읽고 붙였다. 훅을 실제 Claude Code 세션에서 돌려 확인하지는 않았다(훅 입력을 직접 넣어 확인).
- 스크립트 파일이 지시 문서 이름을 명령문에 드러내지 않고 쓰는 것은 막지 못한다. 운영체제 샌드박스가 필요한데 native Windows에서 동작하지 않아 보류했다(`DESIGN_NOTES.md` B8).
- `doc-gate`는 시험 세션에서만 써 봤고 실제 작업 세션에 설치한 적이 없다. `open-items`와 함께 켰을 때 승인 질문이 `open-items`의 결정 목록에 남는지 확인하지 않았다.
- 세션 시작 검사의 플러그인 설치 감지는 사용자 범위 설치로만 확인했다. 프로젝트 범위 설치는 미확인이다.
- 린트는 "위", "아래"처럼 파일 이름 없는 참조를 잡지 못한다. 이번에 사람이 찾아 11곳을 고쳤다. "영어 문장의 스킬 이름" 검사는 탐침으로 확인하지 못했다.
- `INCIDENTS.md`의 #1, #2는 다른 맥락의 상위 모델이 분석했다. 두 건의 원인은 같다: PM이 지시서에 Claude Code의 동작을 사실처럼 적었고, 구현 에이전트가 보고에 "확인하지 못했다"고 적은 항목을 풀지 않고 완료로 쳤다. 이 원인을 막는 절차 둘을 스킬에 넣었다(`claude-code-facts`의 머리 문단, `dispatch-implementer`의 "디스패치 후 PM이 하는 일"). 다만 미확인 항목을 `open_items`에 올리는 흐름은 플러그인이 켜진 세션에서 해 보지 못했다.
- 스킬에 사고 경위, 실측 수치, 프로젝트 이름이 쌓여 있다(공식 도구 `/doctor prompt-audit`이 지적). "하네스는 특정 프로젝트의 내용을 담지 않는다"는 자체 원칙과 글자 그대로는 어긋난다. 호출마다 읽히는 에이전트 정의(`tester.md`, `team-lead.md`)에서는 걷어냈고, 필요할 때만 읽히는 스킬에는 근거로 남겼다(사용자 결정: 국소적이고 자주 틀리지 않는 내용은 스킬에 둔다). 같은 도구를 현재 상태에 다시 돌려 찾은 낡은 사실 여섯 건(쓰는 프런트매터 필드, 없앤 개행 검사, 읽기가 막힌 `RUN_LOG.md`를 가리키던 출처, 에이전트 견본, 새 PM이 읽는 순서)은 고쳤다.
- 절을 가리키는 참조 36곳을 마크다운 링크로 바꿨고 린트가 깨진 링크를 오류로 잡는다. 목록의 항목은 링크의 목적지가 될 수 없어 항목의 이름을 따옴표로 적었다(3곳 — 순서가 바뀌어도 틀리지 않지만 린트가 검사하지는 못한다). 굵은 글씨 소제목을 가리키던 2곳은 제목으로 올려 링크로 바꿨다. 린트는 뜻의 모순을 잡지 못한다 — 고치기 전의 자료에서 사람이 찾은 17건 가운데 린트 3건, 공식 도구 7건이었고 서로 거의 겹치지 않았다.
- `open-items`의 패널 누르기(열고 닫기, 직접 완료 체크, 누른 직후 다시 그려짐, 누른 것이 모델에게 전해짐)는 사용자가 실제 터미널에서 확인했다(2026-11-24). 그때 나온 결함 둘(체크한 줄이 접혀 사라져 다시 누를 수 없음, 계획 글 맨 앞의 `+`·`-`·`*`가 잘림)을 고쳤고, 고친 뒤에도 사용자가 화면에서 다시 확인했다. 계획 관문은 `Edit`·`Write`·`NotebookEdit`·`Agent`만 막고 셸 명령은 막지 않는다. PM이 글로 물은 결정을 스스로 올리게 하는 강제는 없다(관문으로 목록이 차 있으면 알림이 매번 나가므로 먼저 지켜보기로 했다).
- `open-items`의 에이전트별 목록과 지난 기록은 실제 세션에서 파일로만 확인했다(하위 에이전트의 목록이 따로 생기고 PM의 계획이 그대로인 것, 답한 결정이 답과 함께 남는 것). 패널의 에이전트 줄과 지난 기록 줄, 세션이 끝날 때의 정리(`/clear`, 종료)는 실제 화면에서 확인하지 않았다. `$.fs`에 삭제가 없어 정리는 파일을 비우는 것이고 빈 파일이 남는다. `open-items`는 하네스를 설치한 프로젝트에만 켠다(설치기가 `--scope local`로 켬, 사용자 결정). 마켓플레이스가 폴더 원본이라 저장소 폴더를 직접 읽으므로, 켜진 프로젝트에는 작업 중인 버전이 그대로 적용된다. 세션 시작 검사는 프로젝트의 `settings.local.json`, `settings.json`, 사용자 설정의 `enabledPlugins`를 차례로 읽어 "이 프로젝트에 켜져 있는가"를 본다. Claude Code가 실제로 어느 파일을 먼저 따르는지는 확인하지 않았고, `--plugin-dir`로 연 세션은 구분하지 못해 같은 경고가 나온다.
- 글로 물은 결정을 기록하게 하는 턴 종료 검사는 하네스의 훅에서 `open-items` 플러그인으로 옮겼다(플러그인 모듈의 `classic.Stop`). 추가 시간과 세 경우는 `claude -p`에서 쟀다. 대화형 세션에서는 돌려보내는 것과, 이미 결정 대기에 있는 결정을 다시 말했을 때 돌려보내지 않는 것을 각각 관측했다(2026-11-25, 이 변경을 만든 세션). 판정은 작은 모델이라 틀릴 수 있다(결정 요청이 아닌 답 54개 중 1개를 잘못 잡았고, 표본이 작아 95% 구간은 0.3~10%). 판정이 도는 턴은 약 1초, 돌려보내는 턴은 약 4.5초가 더 걸린다. 공식 문서에 따르면 조직이 Claude Code를 관리하는 환경(관리 설정, 팀·기업 로그인)에서는 사용자가 설치한 플러그인의 `classic.*` 훅이 돌지 않는다 — 그런 환경에서는 계획 관문만 돌고 이 검사는 빠진다. 플러그인 API는 문서가 "초기 공개이며 버전마다 바뀐다"고 적는다. 하위 에이전트 보고의 "확인하지 못한 것" 절을 읽어 PM이 목록에 올리지 않고 끝내려 하면 한 번 돌려보내는 검사도 같은 플러그인에 있다 — 무언가 올렸는지만 보고 항목마다 처리했는지는 보지 못하며, 절 제목이 다르면 지나간다. 자동 모드(보고가 `SubagentHandback`으로 전달되는 경우)는 `claude -p`로 재현되지 않아 대화형 세션에서 확인했다 — 보고가 `SubagentHandback`으로 왔고 미확인 2건이 읽혀 턴 끝에 돌려보내졌다(2026-11-25, 1회).
- `claude-code-facts` 스킬은 경위를 빼고 주제별로 다시 썼다(본문 149줄 → 67줄, 사실은 빼지 않음). 공식 문서에 그대로 있는 내용의 인용은 남아 있다. 문서에 없거나 문서와 달랐던 것만 남기는 정리는 하지 않았다.
- 줄바꿈 훅을 없앴으므로 작업 폴더에는 CRLF 파일과 LF 파일이 섞인다. 저장소 안은 `.gitattributes`가 LF로 통일한다(임시 프로젝트의 실제 세션에서 확인).
- 옛 `RUN_LOG.md`를 에이전트가 읽지 못하므로, 다른 문서에 남은 "`RUN_LOG.md` <날짜> 항목" 같은 출처 표기는 사람만 따라가 볼 수 있다. 이름 셋(`INCIDENTS.md`, `incidents`, `claude-code-facts`)은 요청서를 쓴 뒤에 바꿨다.
- `CHANGELOG.md`의 `[Unreleased]`가 길다.

## 5. 앵커

| 대상 | 위치 |
|---|---|
| 변경 전체 | `git diff v0.2.3..HEAD`, `git log --oneline v0.2.3..HEAD` |
| 변경 요약 | `CHANGELOG.md` `[Unreleased]` |
| 테스트 | `scripts/test-harness-hook.py` 376건, `scripts/test-incidents.py` 58건, `scripts/test-split-doc.py` 45건, `plugins/open-items` 99건, `plugins/doc-gate` 28건. 린트 통과(`python scripts/lint-harness.py`) |
| 훅 연결 | `.claude/settings.json`의 `hooks` 블록, 구현은 `scripts/harness-hook.py` |
| 플러그인 | `plugins/open-items/README.md`, `plugins/doc-gate/README.md`, `.claude-plugin/marketplace.json` |
| 실측 기록 | `.claude/skills/claude-code-facts/SKILL.md` |
| 공식 문서(훅·플러그인은 실험이 아니라 이 문서들로 대조해 달라 — 사용자 지시) | 플러그인: https://code.claude.com/docs/en/plugins/components · https://code.claude.com/docs/en/plugins/loading · https://code.claude.com/docs/en/plugins/manifest-reference · 플러그인 모듈 API: https://code.claude.com/docs/en/plugins/mods/events · https://code.claude.com/docs/en/plugins/mods/api · https://code.claude.com/docs/en/plugins/mods/reference · https://code.claude.com/docs/en/plugins/mods/admin · headless: https://code.claude.com/docs/en/headless · hooks: https://code.claude.com/docs/en/hooks · settings: https://code.claude.com/docs/en/settings · permissions: https://code.claude.com/docs/en/permissions · skills: https://code.claude.com/docs/en/skills · sub-agents: https://code.claude.com/docs/en/sub-agents · plugins: https://code.claude.com/docs/en/plugins |
| 검증 방법론 | `.claude/skills/claude-code-facts/SKILL.md` "공식 문서 인용의 검증 방법" |

## 6. 절차 상기

- 검토자는 r1-review를 쓴다(이 폴더의 다른 파일과 같은 CRLF). 작성자는 r2-response(응답 + 적용), 검토자는 r3-signoff.
  4문서가 상한이고, 세 번째 문서부터 새 논증을 열지 않는다. 서명 뒤에 새 사실이 나오면 다음 릴리스의 교차검증으로 미룬다.
- 보고 형식: `[수정 필요 / 확인 권장 / 정보] 파일:절 — 무엇이 문제인가 — 근거 — 제안` 한 줄씩, 마지막에 심각도별 집계.
  문제가 없는 축(A~E)도 "이상 없음"으로 한 줄. B·C축은 **대조한 항목의 수와 전수인지 표본인지**를 적는다.
- 검토자는 r1 파일을 **생성만** 한다. 다른 파일은 수정하지 않는다. 훅이 켜진 폴더이므로 `reviews/` 밖에 md를 만들면 멈춘다.
- 하위 에이전트를 쓰는 검토자는 `INCIDENTS.md`·`HANDOFF.md`·`ORCHESTRATION.md`를 하위 에이전트가 읽지 못한다는 점을 알아야 한다. 옛 `RUN_LOG.md`는 검토자 자신도 읽지 못한다(훅). 그 내용이 필요하면 사용자에게 요청한다. 필요한 부분은 지시문에 담아 준다.
