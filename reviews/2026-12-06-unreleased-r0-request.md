# 릴리스 교차검증 요청 — 태그 `v0.2.3` 이후 커밋 74개 전체

**작성**: 변경을 만든 쪽(하네스 작업 세션의 PM).
**성격**: 검토자는 이 문서를 읽고 저장소를 직접 보고, 공식 Claude Code 문서와 대조해 `reviews/2026-12-06-unreleased-r1-review.md`를 쓴다. 절차는 [release-review 스킬](../.claude/skills/release-review/SKILL.md)에 있다. 지난 요청서 [2026-11-21 r0](2026-11-21-unreleased-r0-request.md)는 검토되지 않았고, 이 요청서가 그 범위를 포함해 `v0.2.3` 이후 전부를 덮는다.

## 0. 이번 검토가 다른 점

- **한 라운드다.** 사용자가 정했다: 검토자는 r1만 쓴다. 사용자가 요청하지 않는 한 r2·r3(응답·서명)은 없다. 작성자는 사용자가 받아들인 r1의 항목만 고친다.
- 전부 **미시험**이다. 이 상태의 하네스로 프로젝트를 운행한 적이 없다.
- **푸시하지 않았다.** 태그도 실운행 시험 뒤로 보류했다(`release-review` 스킬 "릴리스 규칙").
- 근거는 사고 기록이 아니라 대부분 날짜가 붙은 사용자 결정과 측정이다. 사용자 결정인 항목의 정책 자체는 판정하지 않아도 된다. 근거가 적힌 대로 실재하는지, 겹치는지, 담은 곳이 맞는지를 본다.

## 1. 무엇이 바뀌었나 (주제별)

74개 커밋을 아래 16개 주제에 하나씩 넣었다. 모든 커밋이 정확히 한 행에 있고 건수의 합은 74다. 한 커밋이 여러 주제에 걸치면 가장 큰 변경 쪽에 넣고 걸친 부분은 칸에 적었다. 근거는 커밋 메시지의 "왜"에 적힌 것만 옮겼다.

| 주제 | 바뀐 것 | 어디 | 커밋 (건수) | 커밋이 적은 이유 |
|---|---|---|---|---|
| A 지시 문서 축소·합침 | 필수 읽기 825줄을 줄이고 절차를 스킬로 옮김. `ORCHESTRATION.md`를 `CLAUDE.md`에 합치고 삭제(문장 16개쯤 뺌). 줄 수 상한 대신 내용 판단 | `CLAUDE.md`, 스킬 `project-docs`·`pm-session`·`plan-review`·`tester-round`·`release-review`, 린트 | 849a5e8 f046818 c69a03b 34793b1 (4) | 사용자 결정 2026-11-18~19. 공식 문서(best-practices, memory) 원문 재확인. `@` 가져오기·하위 에이전트 수신 실측(2.1.332) |
| B 낡은 참조·사라진 문장 | r1 지적 반영, 사라진 문장 복원, 없는 절을 가리키던 참조를 링크로, `/doctor prompt-audit` 지적, `DESIGN_NOTES.md`·README·스킬의 어긋난 문장 | 지시 문서, 스킬, `DESIGN_NOTES.md`, README, 플러그인 설명 | 5bc7adb 975a16d 1faa787 0950e62 34cc3b9 55bc193 58bb1d9 (7) | 2026-11-18 r1 검토, 사용자 승인(2026-12-05~06). 1faa787은 에이전트 정의 `omitClaudeMd: true`도 함께 |
| C 기록 파일 재구성 | `RUN_LOG.md`를 사고 기록 `INCIDENTS.md`로 좁힘 → 대기열로 바꿈, 정리 에이전트 신설. `DECISIONS.md`·`CHANGELOG.md` 삭제(이유는 기획 문서·커밋 메시지로). 빈 `INCIDENTS_SUMMARY.md` | `scripts/incidents.py`, 스킬 `incidents`·`incidents-summary`·`spec-writing`, 에이전트 `incidents-summarizer`, 훅 | d161675 0d8132d e3065b6 3d77cd0 3680a6e e1d1827 113014e ecf5e78 (8) | 사용자 결정 2026-11-20~12-05. 실측: DECISIONS 쓰기 62 대 읽기 5, CHANGELOG 읽기 91건 중 약 40건은 자리 찾기 |
| D `claude-code-facts` 스킬 | `harness-limits`를 개명하고 사실만 남겨 다시 씀, 실측 사실 추가, 사고 #1~#3의 절차 조치 | `.claude/skills/claude-code-facts`, `dispatch-implementer` | de9fd20 4a66900 6a74845 a1a75dd d30ec04 (5) | 사용자 지시와 실측. 4a66900은 사고 #1~#2 원인(확인하지 않은 전제를 사실로 적음)의 절차 조치 |
| E HANDOFF 쪽지 | 고정 점검표를 인수인계 쪽지로 되돌림 → 읽지 않은 쪽지 관문을 없애고 시작 알림만, 읽기·쓰기·clear를 승인으로, 윗줄 칸 변경, 옛 형식 clear | `scripts/handoff.py`, `HANDOFF.md`, 스킬 `handoff-writing`, 훅 `guard`·`selfcheck`, `.rgignore` | b35032c 7c5d4ac 92444b2 44a18c0 8927d9f (5) | 사용자 결정 2026-12-05. 관문이 겹쳐 두 번 돌려보낸 것을 시험용 폴더에서 봄 |
| F 지시 문서·훅 코드 보호 | 지시 문서 `Edit` 규칙을 deny → ask로, `doc-gate` 플러그인 삭제, 셸 쓰기·지우기·PowerShell을 훅이 처리, 보호 목록 `PROTECTED_DOCS` 한 곳, 훅 코드도 보호 | `.claude/settings.json`, `scripts/harness_hook/docs_rules.py`·`shell.py`, 린트 | 4e67dd5 ac9d625 155802e 9dd4f12 (4) | 사용자 결정 2026-12-04~06. 실측: ask는 Edit·Write를 승인 요청으로 넘기지만 셸 리다이렉션은 통과. 2026-12-06 실측으로 지우기·PowerShell 구멍 셋 |
| G1 훅 모드 추가·정리 | 훅 모드 추가(반복 실패, 하위 에이전트의 문서 읽기 차단, 거짓 차단 줄이기, 차단 기록)와 제거(줄바꿈 훅, 호출 기록 `dispatch.tsv`), 줄바꿈은 `.gitattributes`로, 세션 시작 검사 | `scripts/harness-hook.py`, `.claude/settings.json`, `.gitattributes`, 린트 | 82baa0f 2f16cb9 43d5a03 cac2c30 c827588 6e512db 8273229 (7) | 사용자 지시 2026-11-20~21과 r1 지적. 줄바꿈: `INCIDENTS` 옛 #2, 실제 세션에서 쓰기 도구가 LF로 덮어써도 git 변경은 한 줄. 8273229: 같은 일 횟수를 세지 못함 |
| G2 훅 코드·문구 구조 | `harness-hook.py`를 입구와 `scripts/harness_hook/` 여섯 파일로 쪼갬, 훅 문구를 `.claude/hook-messages.md`로 뺌(`smoke-round` 스킬 삭제 포함), 훅 목록 `HOOKS` 한 곳, 세션 시작 문구를 사실 진술로, 안 쓰는 상수 삭제 | `scripts/harness_hook/`, `.claude/hook-messages.md`, 린트 | a36bc26 3ae455d c813b39 b25429d b07d232 (5) | 사용자 지시 2026-11-27~12-05. 2,019줄·함수 102개. c813b39: 공식 hooks 문서의 "Add context for Claude" 권고 |
| H 시크릿 파일·키 값 | 시크릿 파일 읽기·쓰기와 키 값 쓰기·커밋을 훅이 차단, 기록에서 값 가림, `.gitignore` 안내 | `scripts/harness_hook/secret_*.py`, `.claude/settings.json`, `.gitignore`, 스킬 `coding-guide` | 37ef32c (1) | 사용자 결정. 기록 약 14만 5천 줄에 후보 패턴을 돌려 오탐률 측정: 접두사 키 값·파일 이름은 0 |
| I 하위 에이전트 호출 구조 | `Agent(general-purpose)`·`Agent(claude)` 거부, `implementer`·`plan-reviewer` 정의 신설, 정의 모두 `omitClaudeMd`, `CODING_GUIDE.md`를 스킬 `coding-guide`로, 정의에서 운행 수치 제거 | `.claude/settings.json`, `.claude/agents/`, 스킬 `coding-guide` | b2abb38 e605a0c (2) | 사용자 결정. 실측(2.1.332): 거부 규칙이 종류 생략 호출도 막음, `omitClaudeMd`가 `CLAUDE.md`를 뺌 |
| J `open-items` 플러그인 | 진행 상태 패널·계획·결정 대기, 하위 에이전트별 목록, 패널 누르기, 지난 기록 분리, `remove`/`undefer`, 내장 작업 도구 거부, 하위 에이전트의 계획 관문, 턴 종료 검사를 훅에서 플러그인으로 이동 | `plugins/open-items/`, `.claude-plugin/marketplace.json` | a71792b bd787a5 d52f0eb 53b5343 0ef3d6c b331250 35e4a01 f584577 ceca2f3 7d401f4 (10) | 사용자 지시 2026-11-19~12-04. a71792b는 `doc-gate`도 추가(4e67dd5가 삭제). f584577: 시험용 폴더 세션에서 `drop` 오용 |
| K 린트 | 낡은 참조를 지시 문서 밖(.py·.sh·.json·README)까지, 분량 검사 둘을 설계 기준으로, 영어 스킬 언급 정규식 수정, 설치본의 하네스 전용 경로 | `scripts/lint-harness.py` | 7f2dcff 3b76007 d8c570f ed268e6 (4) | 사용자 결정 2026-12-04~05. 쪼개기 때 낡아진 참조를 사람이 훑어 찾았음. `--strict`가 HEAD에서 7건 실패하던 것 |
| L 훅 시험 러너 | 입구 하나와 묶음 9개(`--list`, 이름·`-k`로 고르기), `-j N` 병렬 | `scripts/test-harness-hook.py` | a52fba2 0904c4c (2) | 전체 실행 약 8분. 사용자 승인 순서 2026-12-06. `-j 4`는 직렬 262초 대 103~109초 |
| M 설치기·저장소 위생 | 설치기가 `open-items`를 그 프로젝트에만 켬(`--scope local`), `DESIGN_NOTES.md` 복사 중단, `logs/`·`OPEN_ITEMS/`·`__pycache__/` 제외 | `scripts/install-into-project.sh`, `.gitignore`, README | 6d4bf29 a83c80e 8ffaa46 59625d9 (4) | 사용자 결정 2026-12-05. 59625d9: `--force`가 프로젝트의 같은 이름 문서를 덮어씀 |
| N 기획 문서 분할 | 제목 단위로 나누고 이어 붙여 바이트 비교하는 `split-doc.py` | `scripts/split-doc.py`, `scripts/test-split-doc.py` | f8da53e (1) | 커밋 메시지에 "왜"가 적혀 있지 않다(제목만) |
| O 릴리스 검토 절차 | "고치기 전에 후보·근거 표를 먼저 보인다" 절, 린트와 `/doctor prompt-audit`을 둘 다 돌림, 지난 요청서·검토 파일, 첫 `Edit` 거부 규칙 | 스킬 `release-review`, `reviews/` | 943c27b f20bc58 9926b52 a02ddf0 4af7ac3 (5) | 사용자 요구 2026-11-02. 기획 문서에는 강제하지 않기로 사용자가 정함 |

행 16개(A~O, G는 G1·G2). 건수 합 4+7+8+5+5+4+7+5+1+2+10+4+2+4+1+5 = 74.

## 2. 검토 범위

- 기준 태그 `v0.2.3`, 범위 `v0.2.3..HEAD`(HEAD `9dd4f12`), 커밋 74개, 변경 파일 72개(+14,711 −1,429). 작업 트리는 깨끗했다. 푸시하지 않았다.
- 보는 법: `git log --reverse v0.2.3..HEAD`(커밋 메시지는 왜·무엇을·확인·한계 순), `git diff --stat v0.2.3..HEAD`, `git diff v0.2.3..HEAD -- <경로>`. 현재 파일 87개(`git ls-tree -r --name-only HEAD`).
- 범위 밖: 이 하네스를 설치한 다른 저장소의 프로젝트 파일, 보류한 태그와 릴리스 커밋. `reviews/`의 지난 문서는 근거로 삼지 말고 현재 상태를 직접 본다.
- 제외: `HANDOFF.md`·`INCIDENTS.md`·`RUN_LOG.md`는 이 요청서의 근거가 아니다. 훅(`guard`)이 읽기를 막거나 승인 창으로 돌린다(`HANDOFF.md`는 승인 창, 나머지는 차단). 하위 에이전트를 쓰면 이 점을 알려 준다.

## 3. 무엇을 확인하나 (무거운 것부터)

각 항목에 판정(이상 없음 / 수정 필요 / 확인 불가)을 달아 달라. 공식 문서 대조는 문서를 직접 받아 원문 한 줄과 URL로 쓴다.

1. **옮기다 사라진 규칙.** 문서의 규칙을 훅·권한 규칙·스킬로 옮긴 커밋(34793b1, 8273229, a36bc26, 37ef32c, 849a5e8, f046818)에서 규칙이 빠졌는지, `git show v0.2.3:ORCHESTRATION.md`와 현재 `CLAUDE.md`·스킬·`.claude/hook-messages.md`를 대조한다. 커밋이 스스로 밝힌 미이전: a36bc26의 `smoke-round` 두 문장(실기기 조작을 에이전트에 맡기지 않는다, 코드를 다시 올렸으면 프로세스를 재시작한다). 8273229는 3회 연속 실패 횟수를 PM 대화 안에만 둔다.
2. **권한 규칙의 뜻.** `.claude/settings.json`의 `Edit(CLAUDE.md)`(155802e는 "어느 깊이든 맞음"이라 적음), `Edit(.claude/agents/**)`, `Edit(scripts/harness_hook/**)`, `Read(HANDOFF.md)`, `Read(**/.env)`가 공식 권한 문서의 경로 매칭 규칙에서 문서가 말한 대로 맞는지. `Edit(...)`가 `Write` 도구에도 걸리는지, `Read(...)`가 `Grep`에 걸리는지. ask와 deny의 차이, "어떤 모드도 ask를 자동 승인하지 않는다"(4e67dd5), 승인 창이 없는 실행(`-p`, 백그라운드 하위 에이전트)에서 ask가 거부로 처리된다는 주장.
3. **훅 등록과 입출력.** `PreToolUse`·`PostToolUseFailure`·`SessionStart` 등록과 matcher(`Read|Grep|Glob|Bash|PowerShell`의 `PowerShell` 도구 이름), 입력 필드(`tool_input.command`, `agent_id`, `session_id`), 출력(`permissionDecision: "ask"`가 allow 규칙보다 우선한다는 44a18c0의 주장, 종료 코드 2의 차단, 사유가 모델에게 가는지), `SessionStart` 표준 출력이 모델 맥락에 들어간다는 것(c813b39는 "문서 문장으로는 찾지 못했다"고 적음), 문구를 ASCII 이스케이프로 내는 이유.
4. **하위 에이전트 정의와 `Agent(...)` 거부.** `Agent(general-purpose)`·`Agent(claude)` 문법과 "종류를 생략한 호출도 걸린다"는 주장, `omitClaudeMd`·`skills`·`tools:`(MCP 도구 이름을 적어야 보인다는 7d401f4)·`model: fable`(113014e은 본래 호출 경로에서 적용되는지 미확인)이 sub-agents 문서의 프런트매터와 맞는지, `fork`가 안 막히는 것.
5. **플러그인 `open-items`.** `.claude-plugin/marketplace.json`, `plugins/open-items/.claude-plugin/plugin.json`, `hooks/hooks.json`의 구조, `classic.Stop` 훅과 `$.tool.register`·`argumentHint` 사용, "조직이 관리하는 환경에서는 `classic.*` 훅이 돌지 않는다"(35e4a01)와 "플러그인 API는 초기 공개"라는 문서 주장, 세션 시작 검사가 `enabledPlugins`를 읽는 순서(6e512db).
6. **README와 실제.** 훅 표(여섯 모드), 승인 규칙 표, 설치 그림(복사되는 것·안 되는 것), 시험 옵션 한 줄, 스킬·에이전트 개수가 실제 파일과 맞는지. 설치기 `scripts/install-into-project.sh`가 복사하는 파일이 README와 같은지.
7. **`claude-code-facts` 스킬 대 공식 문서.** 이 스킬의 사실 진술(PowerShell 도구가 `Bash` 거부 규칙이 있으면 경고 없이 꺼지고 `CLAUDE_CODE_USE_POWERSHELL_TOOL=1`로 켜진다, 승인 창에 "이 세션 동안 허용"이 없다, 자동 모드의 `SubagentHandback`, 훅의 차단과 권한 규칙의 순서)을 문서와 대조한다. 71행의 실측 예시는 `CODING_GUIDE.md`로 남아 있다(ac9d625가 고치지 않음).
8. **문서 간 모순·낡은 사실.** `CLAUDE.md`, 스킬 15개, 에이전트 정의 9개, `.claude/hook-messages.md`, `DESIGN_NOTES.md`, README 사이의 모순. 커밋이 밝힌 남은 곳: 훅의 루트 문서 이름 목록에 `DESIGN_NOTES.md`가 남음(59625d9), `release-review` 스킬이 설치본에 없는 문서를 가리킴(59625d9), README 49행과 `handoff-writing` 50행의 `clear` 설명이 옛 형식 경우를 안 적음(8927d9f).
9. **기록 파일의 역할.** `open-items`(진행·결정 대기) / `INCIDENTS.md`(대기열) / `HANDOFF.md`(인수인계) / `logs/`(차단·실패 기록) / 기획 문서의 이유 줄이 겹치지 않는지, 어디에도 속하지 않게 된 정보가 있는지(`DECISIONS.md`·`CHANGELOG.md` 삭제 뒤).
10. **보호 목록의 일치.** `settings.json`의 승인 규칙과 `PROTECTED_DOCS`(훅 코드 포함)가 서로 맞는지, 린트의 어긋남 검사가 실제로 한쪽 누락을 잡는지. 승인 규칙만 있고 목록에 없는 경우는 린트가 보지 않는다(155802e).
11. **훅 코드 보호의 대가.** 9dd4f12 이후 하네스 폴더 세션에서는 훅 코드를 고칠 때마다 승인 창이 뜨고 승인 창이 없는 실행에서는 거부된다. 이 비용이 문서에 적혀 있는지, 시험·설치 스크립트·스킬이 시키는 정당한 명령이 막히지 않는지.
12. **필요성 축.** 1절의 각 주제에 대해 근거가 실재하고 변경을 뒷받침하는가, 이미 있는 규칙과 겹치는가(예: 훅 문구와 스킬의 같은 문장), 담은 곳이 맞는가(매 세션 읽히는 `CLAUDE.md`에 둘 것인가, 훅으로 강제할 것인가, 스킬에 둘 것인가). 판정은 "근거 충분 / 약함 / 없음"까지고, 사용자 결정인 행은 정책을 판정하지 않는다. 특히 N(근거 미기재), G2 문구 파일과 H 시크릿의 비례성.
13. **알려진 한계의 처리.** 4절의 항목 가운데 푸시 전에 고쳐야 하는 것과 두어도 되는 것을 가른다.

## 4. 알려진 한계와 확인하지 못한 것 (HEAD에서 유효한 것)

| 항목 | 커밋 |
|---|---|
| 새 ask 규칙의 승인 창과 승인 뒤 반영을 실제 대화형 세션에서 보지 못함. 이 세션에서 `pm-session` 편집에 승인 창이 뜨지 않았다고 적힘. 승인 창 사실 한 줄(2026-11-27 관측)은 그 뒤 버전에서 다시 재지 않음 | 4e67dd5 9dd4f12 155802e 58bb1d9 d30ec04 |
| 실측 대부분이 `claude -p`(화면 없음)와 가짜 훅 이벤트. 대화형, 백그라운드 하위 에이전트, `fork`·팀원·워크플로, 실제 PowerShell 이벤트, 하위 에이전트의 실제 세션은 보지 못함 | 44a18c0 155802e 37ef32c 7d401f4 3ae455d |
| PowerShell 읽기 목록이 일부러 좁다: 괄호·중괄호가 든 명령, 변수 대입, 목록 밖 별칭(`select`·`sort`·`%`), `Get-Content X \| ConvertFrom-Json`, 이름만 언급하는 명령, `Test-Path`도 승인 요청·차단 | 155802e 44a18c0 |
| 훅이 알아보지 못하는 우회: 스크립트 파일을 써서 실행, 목록 밖 쓰기 수단(`patch`, `curl -o`), 와일드카드·이어 붙인 이름, `grep -r`·`git grep`, `[IO.File]`, `git mv`·`git diff --output=`·`git apply`, 폴더 통째 삭제, `cd` 뒤 이름만. 운영체제 샌드박스는 native Windows 미지원으로 보류 | 4e67dd5 44a18c0 155802e 37ef32c 0d8132d |
| 오탐으로 막히는 것을 사용자가 그대로 둠(내용을 안 보는 `.env` 언급 명령, 자리표시자 키 값 쓰기, 무시되지 않은 미추적 시크릿이 있으면 `git commit -a`) | 37ef32c |
| 이미 설치된 프로젝트에는 따라가지 않음: 설정·훅·문구 파일·`handoff.py`는 한 묶음으로 갱신해야 하고, 옛 입구만 있는 폴더에 `--force` 없이 설치하면 경고 없이 옛 동작. 옛 `CODING_GUIDE.md`·`ORCHESTRATION.md`·`DESIGN_NOTES.md` 사본이 남음 | 3ae455d 4e67dd5 8273229 34793b1 e605a0c 59625d9 9dd4f12 |
| `open-items`: 패널의 에이전트 줄·지난 기록·`/clear` 정리·흐린 안내 글의 화면 확인 전, 조직 관리 환경과 자동 모드 보고 경로, `tools:`에 `open_items`가 없는 사용자 정의 에이전트는 쓰기가 계속 막힘, `TodoWrite` 거부는 단위 테스트만, 플러그인 버전 `0.1.0` 그대로 | 35e4a01 a1a75dd 7d401f4 ceca2f3 0ef3d6c |
| `HANDOFF.md`: 빈 파일·공백만·줄머리 둘뿐인 쪽지도 옛 형식으로 분류돼 `clear`가 지움, 시작 훅이 git 무응답이면 최악 약 9초, 쪽지를 담은 커밋 뒤 `written`은 "0건(쪽지를 담은 커밋 포함)", 저장소의 `HANDOFF.md`에 쪽지를 쓰면 `test-handoff.py`가 실패 | 44a18c0 8927d9f |
| 문구·구조: 문서 역할 목록(`ROOT_DOCS`·`DIR_ROLES`)과 `open-items` 문구가 코드에 남음, `hook_label()`에 모드 이름이 한 번 더 적힘, 입구 머리 설명의 "내부 오류는 종료 0"이 부품을 못 불러오는 경우엔 틀림 | a36bc26 b07d232 3ae455d |
| 린트: 뜻만 낡은 문장, 개수·사실 주장, 경로 없이 이름만 적은 것을 못 잡음. 내장 에이전트 이름(`Explore`)이나 코드 블록의 예시 경로는 오류로 잡힐 수 있음. "책임이 하나인가"는 호출자 수로만 봄. 4)번 검사의 오탐률 미상 | 3b76007 d8c570f |
| 시험 러너: `-j` 자체를 지키는 시험 없음, 자식 강제 종료·Ctrl-C 미시험, 자식별 시간 제한 없음, 직렬 393초·`-j 4` 169초는 한 번 잰 값, Python 3.12 이상 갈래 미실행(기기는 3.11), 시험이 남긴 옛 임시 폴더는 안 지움 | 0904c4c 9dd4f12 |
| 기록·분석: 정리 에이전트의 `model`·`skills`가 본래 호출 경로에서 적용되는지 미확인, 한 줄 `INCIDENTS_SUMMARY.md`를 처음 읽고 덮어쓰는 것은 돌려 보지 않음, 사고 #3·#5가 두 번을 넘었지만 장치로 옮기지 않음(사용자가 지켜보기로), `DECISIONS.md` 삭제 뒤 이유 줄을 적었는지 확인하는 장치 없음 | 113014e ecf5e78 d30ec04 3680a6e |
| 검증 자료: 훅 재측정 자료는 하네스 작업 세션 하나(실제 명령 1,972개), 시크릿 측정은 기록 약 14만 5천 줄. 각 확인은 1~3회 관찰이라 통계가 아님 | 4e67dd5 37ef32c e605a0c |

## 5. 검사 실행 방법

저장소 루트에서 실행한다. 출력은 저장소 밖 파일로 돌린다.

| 명령 | HEAD에서 기대하는 끝줄 |
|---|---|
| `python scripts/test-harness-hook.py -j 4` (약 3분, 묶음 목록은 `--list`) | `2269 passed, 0 failed` |
| `python scripts/test-handoff.py` | 134건 통과 |
| `python scripts/test-incidents.py` | 140건 통과 |
| `python scripts/test-split-doc.py` | 45건 통과 |
| `PYTHONIOENCODING=utf-8 python scripts/lint-harness.py --strict` | `ERROR 0`, `BUDGET 0` |
| 플러그인 시험: 커밋 7d401f4·58bb1d9가 `claude plugin test`로 105건 통과를 적음 | 명령의 인자는 어느 커밋에도 적혀 있지 않다(저장소 문서에서도 못 찾음). 검토자가 `plugins/open-items/`에서 실행 방법을 찾는다 |

일부 묶음만: `python scripts/test-harness-hook.py stale-refs messages`(끝줄이 "부분 실행: ... 전체 통과가 아님"으로 나온다).

## 6. 검토자가 돌려줄 것

- 파일 하나 `reviews/2026-12-06-unreleased-r1-review.md`를 **생성만** 한다. 다른 파일은 고치지 않는다. 훅이 켜진 폴더라 `reviews/` 밖에 md를 만들면 멈춘다. 이 폴더의 다른 파일과 같은 줄바꿈(CRLF)으로 쓴다.
- 지적마다 심각도(**푸시 전 수정 필요 / 수정 권장 / 참고**), 근거(`파일:줄`, 그리고 Claude Code 동작에 대한 주장은 검토 중에 받은 공식 문서의 원문 한 줄과 URL, 기억으로 쓰지 않는다), 제안을 적는다.
- 3절 1~13항마다 판정을 한 줄씩. 대조한 항목 수와 전수인지 표본인지를 적는다.
- 공식 문서 주소: hooks `https://code.claude.com/docs/en/hooks`, permissions `.../permissions`, settings `.../settings`, sub-agents `.../sub-agents`, skills `.../skills`, plugins `.../plugins`, headless `.../headless`.
- 검토를 시작하기 전에 `python scripts/lint-harness.py --strict`와 `/doctor prompt-audit`을 돌릴 것을 `release-review` 스킬이 권한다. 뒤의 것은 사용자가 세션에서 직접 입력한다.
