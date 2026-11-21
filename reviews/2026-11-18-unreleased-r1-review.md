# 릴리스 교차검증 검토 — `[Unreleased]` 2026-11-18 구조 정리 1~3단계 (r1)

**작성**: 검토자(사용자가 하네스 폴더에서 연 세션, 개설 방법 ⓐ). 변경을 만들지 않았다.
**대상**: `git diff d161675..f046818`(커밋 `849a5e8`, `f046818`), 요청서 `reviews/2026-11-18-unreleased-r0-request.md`.
**검토일**: 2026-11-19. 이 문서 말고는 어떤 파일도 고치지 않았다.

## 0. 결론

**지금 상태로는 서명하지 않는다. "수정 필요" 5건을 고친 뒤 서명할 수 있다.** 줄이는 방향과 그릇 선택(훅·린트·스킬)은 타당하고, 줄이면서 통째로 사라진 큰 규칙은 없다. 문제는 새로 만든 기계 장치 쪽이다.

- 줄바꿈 훅이 **이미 있던 파일의 줄바꿈을 통째로 뒤집는다**(재현함). `CODING_GUIDE.md` §7과 정면으로 어긋난다.
- 구현 지시서 검사 훅이 **스킬에 적힌 골격 제목을 그대로 쓰면 블록 두 개가 빠져도 통과시킨다**(재현함).
- 새 규칙 "문서에는 현재 상태만 쓴다"가 `DECISIONS.md`의 정의(번호·날짜·변경 이력을 덧붙인다)와 충돌한다.
- `tester.md` 머리말이 엄격한 YAML로는 파싱되지 않는다. **세 릴리스째 "원인 미규명"인 "`tester`만 목록에 없다"의 유력한 원인**이고, 새 린트의 머리말 검사는 이것을 통과시킨다.
- `spec-writer.md`가 없어진 절을 가리킨다(린트가 못 잡는 형태).

## 1. 검토 방법과 한계

| 항목 | 방법 |
|---|---|
| A축 대조 | `d161675`의 `ORCHESTRATION.md`·`HANDOFF.md`·`CODING_GUIDE.md` 791줄을 줄 단위로 현재의 필수 읽기·에이전트 정의·스킬 전체와 기계 대조했다. 글자 그대로 남은 줄(주로 스킬로 옮긴 것)은 "있음"으로 치고, **그대로 남지 않은 비어 있지 않은 줄 292개(159 + 46 + 87)는 전부 읽어** 현재 위치를 검색으로 찾았다. 규칙 단위로 세면 약 111개다(셈은 검토자 기준). **전수다.** 다만 글자 그대로 옮겨진 줄은 "존재"만 확인했고 뜻을 다시 읽지는 않았다 |
| 공식 문서 | `curl`로 원문 마크다운 7개를 전량 받아 파일로 두고 `grep`했다(`WebFetch` 미사용 — 잘림 없음). hooks 294,423바이트, settings 45,980, permissions 92,459, skills 119,799, sub-agents 116,364, memory 55,486, hooks-guide 66,876. 수신일 2026-11-19 |
| 훅 | `scripts/harness-hook.py`를 임시 폴더에서 손으로 만든 이벤트로 직접 실행했다(Windows, Python 3.12.5). 아래 "재현"이라고 적은 것은 이 실행 결과다 |
| 린트 | `python scripts/lint-harness.py` — ERROR 0, BUDGET 11, 종료 코드 0 재현. 필수 읽기 34 + 23 + 96 + 47 = 200줄 재현 |
| 근거 표 | agentview `RUN_LOG.md` 1017·1019·1024·1035·1049·1055행과 `tmp.txt`·`agent_tmp.txt`를 읽었다 |

**검증하지 못한 것**: 실제 Claude Code 세션 안에서의 훅 동작(작성자 실측과 같은 한계 — 이 세션에서 관측한 것은 §9), 대화형 세션의 권한 프롬프트, macOS·Linux, "기록 없음" 행의 사용자 발언 원문(요청서의 인용만 봤다).

## 2. A축 — 잃은 규칙

- [수정 필요] `ORCHESTRATION.md`:"PM 행동 규칙"(50행) ↔ `project-docs` 스킬 61행 — "문서에는 현재 상태만 쓴다 … 결정 번호, 날짜, 누가 정했는지를 문서에 쌓지 않는다"가 `DECISIONS.md`의 정의("항목은 지우지 않고 상태 변경은 날짜와 함께 덧붙인다", 변경 이력·출처)와 충돌한다. 게다가 옛 규칙의 "확정 → `DECISIONS.md` 항목 갱신 + `RUN_LOG.md` 한 줄 → 개정 지시를 한 묶음으로"에서 앞의 둘이 49행에서 빠졌다 — 근거: 옛 `ORCHESTRATION.md` 557행, `plan-review` 34행·`runlog-append` 55행은 여전히 결정 "번호"를 전제한다. 필수 읽기만 읽은 PM은 결정 기록을 멈추는 쪽으로 읽을 수 있다 — 제안: 50행의 범위를 "명세·설계 같은 소유 문서"로 좁히고 "결정의 이유와 변경 이력은 `DECISIONS.md`가 맡는다"를 붙인다. 49행에 "`DECISIONS.md` 갱신"을 되살린다.
- [확인 권장] `ORCHESTRATION.md`:"PM 행동 규칙"(53행) — 비교 실험의 절차 셋(구현 폴더 분리, 출처를 가린 복사본으로 새 에이전트가 평가, 채점 끝까지 출처 매핑 봉인)이 어디에도 없다. "PM이 상대 결과물을 열람하지 않는다"만 남았다 — 근거: 옛 556행, 현재 전체에서 "봉인"·"출처를 가린" 검색 0건 — 제안: 한 줄로 되살리거나 `tester-round` 스킬에 둔다. 요청서 4절의 "일부러 뺀 것"에 없다.
- [확인 권장] `ORCHESTRATION.md`:"루프/폭주 방지 정책"(58행) — "어떤 에이전트든 같은 도구 호출이 2회 연속 실패하면 보고"가 실제로 적힌 정의는 `tester.md` 62행 하나다. 옛 문서의 "다른 에이전트를 새로 만들 때도 이 규칙을 기본으로 넣는다"가 사라졌고 `agent-builder.md`에도 없다 — 근거: 옛 110~112행, 현재 에이전트 정의 검색 — 제안: `agent-builder.md`의 기본 항목에 넣거나 `dispatch-implementer` 6번 블록에 한 줄.
- [확인 권장] `HANDOFF.md` — "다음 운행에서 압축이 일어나면 ID로 `SendMessage` 재개를 1회 실측해 기록한다"는 할 일이 사라졌다. `pm-session`·`dispatch-implementer`에 "미실측" 표시는 남았지만 재라는 지시는 없다 — 근거: 옛 `HANDOFF.md` 28행, `harness-limits` "미측정 항목"에 이 항목 없음 — 제안: `harness-limits` "미측정 항목"에 한 줄.
- [확인 권장] `HANDOFF.md` 22행 — "고치기 전에 후보와 근거 표를 사용자에게 먼저 보인다(`release-review` 스킬)"가 스킬을 가리키지만 스킬에는 그 내용이 없다. 무엇을 보일지(후보 N건, 근거 표 5열, ⓐ/ⓑ 추천)는 `CHANGELOG.md` "추가 예정"에만 있다 — 근거: 요청서 4절이 스킬에 없음을 인정, `release-review` 스킬 전문 — 제안: 스킬에 세 요구사항을 넣거나, 넣기 전까지 `HANDOFF.md`가 `CHANGELOG.md`를 가리키게 한다.
- [확인 권장] `CODING_GUIDE.md`:§2 ↔ `team-lead.md` 34~36행 — 네이밍 항목을 "언어의 표준 관례"로 줄였는데 `team-lead.md` 2a는 이 문서를 "구체적 기준(취향이 아니라)"으로 쓴다. 관례가 하나로 정해지지 않은 항목(C# private 필드 `_` 접두사, `Async` 접미사, JS 상수 표기)은 새 프로젝트에서 병렬 구현자끼리 갈릴 수 있고 team-lead가 댈 기준이 없다 — 근거: 옛 §2.1·§2.2 — 제안: "기존 코드가 없으면 PM이 디스패치 때 인터페이스 계약과 함께 정한다" 한 줄. 정책 판단은 사용자 몫이다.
- [정보] `CODING_GUIDE.md`:§7 — "부득이 스크립트로 바꿀 때는 바꿀 문장을 별도 UTF-8 파일에 쓰고 읽어 넣는다"는 우회법이 사라졌다(검색 0건). 금지만 남았다.
- 그 밖의 규칙은 전부 현재 위치를 확인했다. 팀 구조 그림·등록 에이전트 표·병합 품질 체크리스트의 내용은 `team-lead.md`·`tester.md`와 `ORCHESTRATION.md` "호출 구조"·"검증"에 있다.

## 3. B축 — 스킬로 내린 규칙의 자리

- [확인 권장] `pm-session` 스킬:"PM 종료 체크리스트" 1번 — "README를 사용자가 직접 쓰는지 **착수 시** 묻는다"가 완료 보고 직전에 읽는 목록 안에 있다. 읽을 때는 이미 늦다 — 제안: `project-docs` 스킬의 "새 프로젝트를 시작할 때"로 옮기거나 `ORCHESTRATION.md` "PM이 하는 일"에 한 구절.
- [확인 권장] `dispatch-implementer` 스킬 130~223행 — 옮겨 온 원칙(체크포인트·의미 있는 커밋 이원화, 소규모 수정 경로)이 21KB 스킬의 맨 뒤에 있다. 공식 skills 문서는 압축 뒤 "Claude Code can keep only the start of an invoked skill, so put the most important instructions near the top"이라고 적는다. 소규모 수정 경로는 `smoke-round` 34행이 위치 없이 이름만 부른다 — 제안: 소규모 수정 경로를 앞쪽 독립 절로 올리거나 `smoke-round`가 위치를 가리키게 한다.
- [확인 권장] `project-docs` 스킬 76~81행 — 작업트리 확인 규칙 가운데 "`git add`는 관련된 것만 고른다(`git add -A`를 습관적으로 쓰지 않는다)"는 부를 계기가 없다. 스킬 설명은 "기획 시작·새 문서·문서 이동"뿐이고, `pm-session` 종료 점검 4번은 `git status`만 다룬다 — 제안: `pre-push-check` 스킬이나 종료 점검 4번으로 옮긴다.
- "에이전트의 반박은 실측한다"(본문 68행), 종료 점검(본문 88행에 항목까지 적힘), tester 운영·독립 검증·기획 문서 검토·PRD 분기의 가리키는 줄은 계기가 분명하다. 이상 없음.

## 4. C축 — 훅과 설정

공식 문서와 대조해 **맞는 것**: 이벤트 이름 셋, `matcher`의 `Edit|Write`("match either tool exactly")와 `Agent`(PreToolUse 대상 도구 목록에 있음), 명령형 훅 형식과 `CLAUDE_PROJECT_DIR`(환경변수로도 내보냄), PreToolUse exit 2 = "Blocks the tool call", SessionStart의 "plain-text stdout"이 컨텍스트에 들어감(matcher를 비우면 startup·resume·clear·compact 전부), 하위 에이전트의 도구 호출에도 같은 훅이 걸림, `Edit(**/md-allowlist.txt)`가 Write까지 덮음("Edit rules apply to all built-in tools that edit files"), `ask`는 trust 전에도 적용되고 `allow`보다 먼저 평가됨, `-p`에서는 trust 없이 설정 파일의 훅이 돎.

- [수정 필요] `scripts/harness-hook.py`:`eol` — 섞이지 않은 **기존** 파일도 같은 폴더·같은 확장자의 다수 쪽으로 통째로 바꾼다. 재현: CRLF인 `.js` 둘과 LF인 `.js` 하나가 있는 폴더에서 LF 파일에 `Edit` 이벤트를 주자 그 파일 전체가 CRLF가 됐다 — 근거: `CODING_GUIDE.md` §7 "기존 파일의 줄바꿈을 보존하고 파일 전체를 재포맷하지 않는다", `CHANGELOG.md`의 설명도 "새로 쓴 파일을 … 맞춘다"다. `core.autocrlf`가 꺼진 저장소에서는 한 줄 수정이 파일 전체 diff가 된다 — 제안: 이웃을 따르는 것은 새 파일로 한정한다. 공식 PostToolUse 입력 예시에 `tool_response.type: "create"`가 있으므로 그것으로 가른다(`Edit`는 항상 기존 파일). 기존 파일은 섞였을 때만 자기 다수 쪽으로.
- [수정 필요] `scripts/harness-hook.py`:`dispatch_check` ↔ `dispatch-implementer` 스킬 28·100행 — 스킬의 골격 제목을 그대로 쓰면 빠진 블록을 놓친다. 2번 골격 제목 "… (이 N개 외에는 수정 **금지**)"가 6번을, 8번 골격 제목 "… 열어야 했다면 **보고**에 적으세요 …"가 7번을 대신 충족한다. 재현: 6번·7번 블록이 없는 지시서가 exit 0으로 통과, 같은 지시서에서 두 제목만 중립으로 바꾸면 exit 2 — 제안: 블록마다 서로 다른 제목 하나를 요구하거나(한 제목이 두 블록을 채우지 못하게), 제목이 블록 낱말로 시작하는지를 본다. 골격 제목도 함께 고친다.
- [확인 권장] `ORCHESTRATION.md`:"구현 에이전트 디스패치 원칙"(79행) — "새 md 파일은 등록되지 않은 위치에 만들 수 없다"는 단정이 실제보다 세다. 훅은 `Edit`·`Write` 도구만 본다(셸 리다이렉션·스크립트는 통과 — `CODING_GUIDE.md` 44행은 줄바꿈 쪽에서 이 한계를 적고 있다). `.markdown`·`.txt`는 대상이 아니고 `.claude/` 아래는 전부 열려 있다(재현) — 제안: "도구로 만들 때 훅이 멈춘다"로 고친다.
- [확인 권장] `.claude/settings.json`:`ask`의 `Edit(**/md-allowlist.txt)` — 공식 문서가 Bash의 파일 명령·리다이렉션까지 적용된다고 적는 것은 **deny** 규칙이다("Read and Edit deny rules apply to …"). ask 규칙이 `echo … >> .claude/md-allowlist.txt`에도 걸리는지는 문서에 없고 재지 않았다 — 제안: 1회 실측해 `harness-limits`에 적는다.
- [확인 권장] `harness-limits` 스킬 117행 — "trust를 수락하지 않은 폴더의 `claude -p`에서 훅은 실행됐다"는 맞지만 대화형에는 옮겨지지 않는다. 공식: "Interactive session: Claude Code holds back hooks from every settings file … until you accept the workspace trust dialog". 이때는 세션 시작 경고(`selfcheck`)도 훅이라 함께 멈춘다 — 제안: 이 문장을 스킬에 덧붙인다.
- [정보] `.claude/settings.json`:SessionStart 명령 — `2>/dev/null || echo`는 bash 문법이다. 공식 `shell` 필드: 기본 bash, "or to powershell on Windows when Git Bash isn't installed". Git Bash는 하네스의 전제이므로 문제는 아니다. `python3`만 있는 macOS·Linux에서는 훅이 전부 꺼지고 경고만 뜬다(요청서 4절의 PATH 약점과 같은 줄기).
- [정보] `scripts/harness-hook.py`:`allowlisted` — `fnmatch`의 `*`는 `/`도 넘는다. `docs/*.md`가 `docs/a/b/deep.md`까지 허용한다(재현). 하위 폴더의 `README.md`와 소문자 `readme.md`는 막힌다(재현) — 의도한 것인지 확인.
- [정보] `scripts/harness-hook.py`:`eol` — CRLF 파일을 `Write`로 덮어쓰면 LF가 되는데, 같은 확장자 이웃이 없거나 동수면 훅이 되돌리지 못한다(재현). PostToolUse만으로는 이전 상태를 알 수 없다.

## 5. D축 — 필요성·비례성 (판정은 근거까지, 수용은 사용자)

| # | 근거 | 그릇 | 비고 |
|---|---|---|---|
| 1 | 충분 | 맞음 | `tmp.txt` 1번·`agent_tmp.txt` 전체와 일치 |
| 2 | 충분 | 맞음 | 다만 강제력은 6절 첫 항목 참조 |
| 3 | 충분 | 맞음 | 1017·1055행이 그대로 뒷받침 |
| 4 | 충분 | 맞음 | 1019행 |
| 5 | 충분 | 맞음 | 1035행. 네이티브 경로에서만 적용된다는 한계는 `CHANGELOG.md`에 적혀 있음 |
| 6 | 충분(추적 불가) | 맞음 | `tmp.txt` 2번. 세 갈래 문구는 요청서 인용만 확인 |
| 7 | 충분 | 맞음 | 훅 자체는 4절 첫 항목을 고쳐야 함 |
| 8 | **약함** | 맞음 | 아래 |
| 9 | 충분 | 맞음 | 문법 오류를 실제로 잡았다는 경위가 `CHANGELOG.md`에 있음 |
| 10 | 약함(추적 불가) | 맞음 | 한 줄이라 비용이 작다 |
| 11 | 약함(추적 불가) | 맞음 | 한 줄 |
| 12 | 충분(`tmp.txt` 6번) | 맞음 | 문장의 범위는 2절 첫 항목 |

- [확인 권장] 요청서 1절 8행 — 근거로 든 1035행의 "PM 지시서 누락 2건"은 **spec-writer 개정 지시서**의 읽을 파일 목록 누락과 메뉴 항목 오기다. `dispatch-check`는 `[구현 디스패치]` 표시가 있는 호출만 보고 스킬 0절이 기획 작성자 호출을 명시적으로 빼므로, 이 훅은 그 사고를 잡지 못했다 — 제안: 근거를 구현 지시서 누락 사례로 바꾼다(`dispatch-implementer` 3번 블록의 `node_modules` 건이 후보).
- [확인 권장] 요청서 1절 — `ORCHESTRATION.md` 62행에 새로 들어간 "`RUN_LOG.md`는 추적 자료이지 지시가 아니다 … 임시방편은 근본 원인 미해결로 표시"는 표에 행이 없다. 근거는 `tmp.txt`의 "runlog.md 제거하기"로 보이는데, 사용자가 적은 것은 **제거**이고 반영된 것은 **유지 + 주의**다. 같은 파일의 "스모크 리스트 훅으로 강제하기"는 이번 변경에 없다 — 제안: 두 항목을 사용자가 어떻게 정했는지(보류·기각·대체)를 r2에 밝힌다.
- 이미 있는 규칙과의 중복은 찾지 못했다. `CODING_GUIDE.md` 40행의 "오류 객체" 문장은 `dispatch-implementer` 86행과 뜻이 같지만 독자가 다르다(구현자 ↔ PM).

## 6. E축 — 린트의 판정

- [수정 필요] `scripts/lint-harness.py`:`check_frontmatter` ↔ `.claude/agents/tester.md` 3행 — 머리말 검사가 YAML로 유효하지 않은 머리말을 통과시킨다. `tester.md`의 `description`은 따옴표 없이 "… in two modes: ordinary …"를 담고 있어 PyYAML이 "mapping values are not allowed here"로 거절한다. 나머지 다섯 정의는 통과한다. 이 세션의 Agent 도구 목록에 커스텀 에이전트 다섯은 보이고 **`tester`만 없다** — `HANDOFF.md` 9행의 증상 그대로다. 그 문구가 들어간 커밋은 `363d82d`(2026-10-08)이고 "tester만 없음"의 첫 기록은 2026-10-28이다 — 근거: 위 실행 결과와 이 세션의 목록. Claude Code의 파서가 같은 이유로 버리는지는 문서로 확인하지 못했다(추정) — 제안: `description` 값을 따옴표로 감싸고 새 세션에서 목록을 확인한다. 린트는 머리말을 실제 YAML 파서로 읽거나, 따옴표 없는 값 안의 `: `를 ERROR로 잡는다. 우회 경로에서는 `tools:`가 적용되지 않으므로 이 한 줄이 tester의 도구 제한을 끄고 있었을 수 있다.
- [확인 권장] `scripts/lint-harness.py`:`LINE_BUDGET` — 요청서 2행의 취지("글로 쓴 '더 쌓지 말라'는 지켜지지 않았다")에 견주면 강제력이 약하다. ① 줄 수 초과는 BUDGET이라 종료 코드 0이다. ② `CHANGELOG.md`는 "3단계가 끝나면 `--strict`를 기본으로"라고 했지만 그대로다(BUDGET 11건이 남아 켤 수 없다). ③ 린트를 자동으로 돌리는 곳이 없어 `HANDOFF.md` 23행의 글에 의존한다. ④ 현재 정확히 200줄이라 여유가 0이다 — 제안: 필수 읽기 합계만은 `--strict`와 무관하게 ERROR로 올린다. 줄이 길어지는 것을 막으려면 바이트 상한을 함께 둔다(지금 약 22KB).
- [확인 권장] `scripts/lint-harness.py`:`SMALL_SKILL_LINES` — 줄 수로 재서 맞는 것을 지적한다. `pm-session`은 본문 26줄이지만 7.6KB, `tester-round`는 18줄에 6.3KB다. 남은 BUDGET 4건은 규칙의 취지("별도 파일일 필요가 있는가")로 보면 오탐이다 — 제안: 글자 수로 잰다.
- [확인 권장] `scripts/lint-harness.py`:`check_references` — 통과시키는 깨진 참조 형태 셋: ① 백틱 없는 `ORCHESTRATION "절"`(다음 절 첫 항목) ② 영어 문장의 "the `x` skill" ③ "`x` 스킬 "절 이름""의 절 이름(`CLAUDE.md` 17·20행은 지금 맞지만 검사되지 않는다).
- [정보] 상한 숫자의 근거 — 200줄: 공식 memory 문서의 "target under 200 lines per CLAUDE.md file"은 파일 하나 기준이고, 하네스는 네 문서 합계에 적용했으므로 공식보다 엄격하다(자동 로드되는 것은 `CLAUDE.md` 34줄뿐이고 나머지 셋은 지시로 읽힌다). 설명 합계 2,500자: 공식 기준은 스킬당 1,536자 절단과 "1% of the model's context window" 예산이다. 2,500자는 공식 근거가 없지만 안쪽이다(현재 2,002자). 30줄·60자·표지 4개는 대조할 공식 기준이 없다.

## 7. F축 — 문서 사이의 정합

- [수정 필요] `.claude/agents/spec-writer.md` 59행 — "see ORCHESTRATION "기획 문서 분할""이 없어진 절을 가리킨다. 그 절은 `project-docs` 스킬에 있다 — 제안: `tech-spec-writer.md` 13행처럼 "the `project-docs` skill"로 고친다.
- [확인 권장] 스킬 안의 낡은 가리킴(글자 그대로 옮기며 남은 것) — `pm-session` 39행 "위 PM 행동 규칙 3번"(위에 없고 번호도 없다), `release-review` 24행 ""알려진 한계"의 검증 방법론"·31행 "아래 "독립 검증""·32행 "바로 위 항목"·33행 ""PM 세션 운영" 아래", `tester-round` 16행 ""알려진 한계"의 fork mode 항목", `dispatch-implementer` 198행 "`CODING_GUIDE.md`의 "외부 npm 의존성 금지" 규칙"(그 문서에 없다 — 변경 전부터)과 157행 "`CODING_GUIDE.md`(신규 …)" — 제안: 스킬 이름으로 바꾼다. "한 글자도 바꾸지 않음"은 이동 검증에는 좋았지만 이 줄들은 예외로 둔다.
- [확인 권장] `README.md` — 낡은 곳: 14행 전제에 `python` 없음 / 42행 "훅 두 개"(네 개다) / 52~60행 설치 확인 그림에 `scripts/harness-hook.py` 없음 / 72행에 `DECISIONS.md`와 `.claude/md-allowlist.txt` 없음 / 78행 "흔한 실수"에 훅이 꺼진다는 말 없음 / 2-5 표에 `Edit(**/md-allowlist.txt)` 없음 / 2-6 표가 스킬 13개 중 7개(`tester-round`·`release-review`·`project-docs`·`pm-session`·`harness-limits`·`ui-mockup` 없음) / 2-3 흐름에 목업 단계 없음.
- [확인 권장] `scripts/install-into-project.sh` — `scripts/lint-harness.py`를 복사하지 않는데 `ORCHESTRATION.md` 3·96행은 린트를 가리키고, 린트에는 "하네스 저장소가 아니라서 … 건너뛰었다"는 설치본용 분기가 있다. 한쪽으로 맞춘다. 설치 때 `.gitignore`의 `.scratch/`도 다루지 않는다(`smoke-round` 20행이 이미 적은 한계).
- [확인 권장] 하네스 `RUN_LOG.md` — 2026-11-18 항목이 1단계 한 줄뿐이다. 2단계(훅 넷, 스킬)와 3단계(다시 쓰기)가 없다. 요청서 5절은 이 항목을 경위의 앵커로 든다 — 근거: `ORCHESTRATION.md` 61행 "PM이 직접 작업한 경우에도 남긴다".
- [확인 권장] `CLAUDE.md`:"필수 선행 읽기" ↔ `ORCHESTRATION.md` 3행 "이 세션이 PM이다" — 공식 sub-agents 문서: Explore·Plan을 뺀 내장·커스텀 서브에이전트는 `CLAUDE.md`를 읽는다("Other built-in and custom subagents load both"). 서브에이전트가 지도를 따라 세 문서를 읽고 자신을 PM으로 읽을 여지가 있다. 변경 전부터의 구조지만 문장이 더 단정해졌다 — 제안: `CLAUDE.md`에 "서브에이전트는 읽지 않는다" 한 줄, 또는 정의 파일의 `omitClaudeMd`.
- `CLAUDE.md` 지도의 13개 스킬 이름과 가리키는 절 이름은 실제와 맞는다. `CODING_GUIDE.md` §1~§7 번호는 에이전트 정의의 참조와 맞는다.

## 8. 집계

| 심각도 | 건수 | 축별 |
|---|---|---|
| 수정 필요 | 5 | A 1, C 2, E 1, F 1 |
| 확인 권장 | 21 | A 5, B 3, C 3, D 2, E 3, F 5 |
| 정보 | 5 | A 1, C 3, E 1 |

"이상 없음"인 축은 없다. B축은 작성자가 걱정한 세 가지 중 종료 점검과 반박 실측은 이상 없고, 작업트리 규칙은 일부(`git add`)가 해당한다.

## 9. 이 세션에서 본 것 (`HANDOFF.md` "세션을 시작할 때 확인할 것")

- 세션 맨 앞에 "하네스 훅 경고"는 없었다. 이 파일은 `Write`로 썼고 직후 바이트를 세니 CRLF 118, LF 단독 0이었다 — 대화형(백그라운드) 세션에서 `eol` 훅이 돌아 `reviews/`의 관례에 맞춘 것으로 보인다. 작성자가 재지 못한 "대화형 세션의 훅"에 대한 관측 1건이다(`md-guard`·`dispatch-check`는 이 세션에서 걸릴 일이 없어 관측하지 못했다).
- Agent 도구 목록: `agent-builder`·`doc-writer`·`spec-writer`·`team-lead`·`tech-spec-writer`는 보이고 `tester`는 없다(6절 첫 항목).
- Agent 도구에 `run_in_background` 파라미터가 없다.
- 세션 모델은 fable이다.

## 10. r2에 바라는 것

수정 필요 5건의 적용 여부, 확인 권장 가운데 사용자 결정이 필요한 둘(5절의 `RUN_LOG.md` 제거 요청과 스모크 훅, 2절의 네이밍 기준)의 결정, `tester.md`를 고친 뒤 새 세션의 목록 관측. 세 번째 문서부터는 새 논증을 열지 않는다.
