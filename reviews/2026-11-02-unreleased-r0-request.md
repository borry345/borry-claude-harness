# 릴리스 교차검증 요청 — `[Unreleased]` 2026-11-02 PJT06 운행 교훈 (v0.2.3 후보)

**작성**: 2026-11-02, 변경을 만든 쪽(PJT06 `embepjt` PM 세션).
**성격**: 4문서(검토 → 응답 → 적용 단위 개정안 → 서명) **바깥의 요청서**다. 검토 대상과 앵커를 넘기는
인계이며 4문서 상한에 세지 않는다. 검토자는 이 문서를 읽고 **`reviews/2026-11-02-unreleased-r1-review.md`**를 쓴다.
검토자 세션은 **사용자가 하네스 폴더에서 직접 연 새 세션**이다(ⓐ 방식 — `ORCHESTRATION.md` "검토자 세션의 개설").

## 0. 이번 검토가 다른 점

이전 두 번(10-20, 10-28)은 **시험 전** 변경의 검토였다. 이번 `[Unreleased]`는 ①~③ 묶음이 **PJT06 운행으로 시험을
통과한 뒤**, 그 운행에서 나온 교훈을 더한 것이다. 따라서 서명이 나면 `[Unreleased]` → `[0.2.3]` 릴리스 커밋·태그로
간다. 검토자는 "공식 문서와 어긋나는가"와 함께 **"릴리스 묶음으로서 자기 정합인가"**(CHANGELOG·HANDOFF·ORCHESTRATION·
스킬·에이전트 정의가 같은 말을 하는가)를 봐 주었으면 한다.

## 1. 검토 대상

하네스 작업트리의 **미커밋 변경**(`git status`: 14파일 수정 + `.claude/skills/smoke-round/` 신규, `git diff --stat`
+101/−18). 그 아래 커밋 `9c23ba4`까지는 10-28에 서명된 상태라 **대상이 아니다**. 검토는 `git diff`로 한다.

| # | 변경 | 위치 |
|---|---|---|
| 1 | `pre-push-check` §1·§6 — 원격 상태를 로컬 추적 참조가 아니라 `git ls-remote`·`git fetch --prune`으로 본다. 기본 브랜치 `main` 가정 제거 | `.claude/skills/pre-push-check/SKILL.md` |
| 2 | 체크포인트 스크립트 첫 커밋 가드(`HEAD` 없으면 exit 2) + `team-lead.md` 8단계 생략 조건 + ORCHESTRATION 이원화 한 줄 | `scripts/checkpoint-commit.sh`, `.claude/agents/team-lead.md`, `ORCHESTRATION.md` "체크포인트/의미있는 커밋 이원화" |
| 3 | tester 병렬 호출 중 전체 스위트 일시 실패 → 보고만, 최종 전체 실행은 PM 3회 | `ORCHESTRATION.md` "tester 단계 운영", `.claude/agents/tester.md` Process 0 |
| 4 | 비용 근거 PJT06 행(tester 8회, Tier 1 호출당 수치, 독립 검증이 잡은 2건) | `.claude/agents/tester.md` "Scope tiers", `ORCHESTRATION.md` "독립 검증"·"예산 힌트" |
| 5 | 소규모 수정 경로 신설(구현자 1명 + PM 전체 스위트 3회, 조건 3개) | `ORCHESTRATION.md` "실행 라운드에서 얻은 규칙" |
| 6 | 압축 뒤 이전 서브에이전트 `SendMessage` 재개 불가 | `ORCHESTRATION.md` "압축을 쓸 때", `.claude/skills/dispatch-implementer/SKILL.md` "디스패치 후" |
| 7 | `plan-review` 전제 — 사용자 결정이 열린 동안 시작하지 않는다 | `.claude/skills/plan-review/SKILL.md` §0, `ORCHESTRATION.md` "기획 문서 독립 검토" 시점 |
| 8 | 에이전트 반박 6/6 근거 | `.claude/skills/dispatch-implementer/SKILL.md`, `ORCHESTRATION.md` "실행 라운드에서 얻은 규칙" |
| 9 | **새 스킬 `smoke-round`** + PM 종료 체크리스트 3번 개정("루트에 자유 이름 체크리스트 md를 만들지 않는다") + `CLAUDE.md`·`README.md` 스킬 목록 | `.claude/skills/smoke-round/SKILL.md`, `ORCHESTRATION.md` "PM 종료 체크리스트", `CLAUDE.md` 반복 절차 행, `README.md` 2-6 |
| 10 | 교차검증 검토자 세션 개설 규칙 본문(ⓐ 사용자 개설 기본 / ⓑ PM 헤드리스 선택, 10-28 C1의 본문 반영) | `ORCHESTRATION.md` "릴리스 교차검증 상한" 마지막 서브불릿, `HANDOFF.md` 해당 줄 |
| 11 | 사본 동기화 `CODING_GUIDE.md` §2.3 Python, `DESIGN_NOTES.md` B6 | 각 파일 |
| 12 | `CHANGELOG.md` `[Unreleased]` "변경됨 (2026-11-02 …)" 절 + 현재 상태 줄, `HANDOFF.md` 지금 상태, 하네스 `RUN_LOG.md` 2026-11-02 항목 | 각 파일 |

## 2. 검토자가 봐 주었으면 하는 것 (공식 문서 기준)

- **A. 스킬 `smoke-round`의 규격과 자리 (#9).** 공식 skills 문서의 프런트매터 규격(`name`·`description`, description
  길이 — 현재 143자, 다른 스킬 79~167자)과 "Create a skill when you keep pasting the same instructions, checklist, or
  multi-step procedure"에 비춰 ① 이것이 스킬이 맞는지(대안: `ORCHESTRATION.md` 본문, `.claude/rules/` 경로 규칙)
  ② description이 자동 로드 판단에 충분한지 ③ 체크리스트 작업 파일을 `.scratch/`에 두고 지우는 규칙이 공식 문서의
  어떤 것과도 충돌하지 않는지(공식은 스크래치 위치를 정하지 않는다고 작성자는 본다) 판단해 달라.
- **B. 체크포인트 스크립트 가드 (#2).** 스크립트가 `permissions.allow`에 등록된 자동 실행 대상이다. 가드가 exit 2로
  멈추는 것이 ① allow 규칙의 의미(승인 없이 실행)와 충돌하지 않는지 ② team-lead 정의의 "report that a checkpoint was
  made"와 정합한지(생략 보고 문장을 넣었다) ③ CRLF인 `.sh`가 Git Bash `sh`에서 동작함은 실측(usage 출력·exit 1,
  빈 저장소에서 exit 2·파일 미추가)했으나 다른 셸은 미실측 — `.gitattributes`를 요구할지 판단해 달라.
- **C. 압축 뒤 `SendMessage` 불가 서술 (#6).** 작성자는 PJT06에서 2회 실측했을 뿐 공식 근거는 없다. 공식 sub-agents
  문서가 "resume a subagent"의 수명을 어떻게 적는지(세션·컨텍스트 압축과의 관계) 확인하고, 서술을 "실측"으로
  한정했는지 봐 달라. 공식이 다른 말을 하면 그것이 우선한다.
- **D. `pre-push-check` §1 명령 (#1).** `git ls-remote --heads --tags origin`과 `git fetch --prune`이 작성자의 주장
  ("추적 참조는 캐시다")을 실제로 뒷받침하는지, 승인 게이트(`settings.json`의 `ask`: `git push`·`commit`·`tag`·`reset`)에
  걸리지 않는 읽기 명령인지 확인해 달라. `ls-remote`는 네트워크를 쓰지만 쓰기가 아니다.
- **E. ORCHESTRATION 줄 수와 중복.** 613줄(10-28 종결 608줄 → +5). 이번에 넣은 "소규모 수정 경로"·"검토자 세션의
  개설"이 **절차**라 스킬로 가야 하는지, 아니면 규칙(언제·누가)이라 본문에 남는 것이 맞는지 판단해 달라. 작성자
  의견: 둘 다 트리거·역할 규칙이고 절차가 아니므로 본문. "병렬 호출과 최종 전체 실행"은 tester.md와 겹쳐 적었다
  (의도적 — 한쪽은 PM 규칙, 한쪽은 tester 행동).
- **F. 릴리스 정합.** `CHANGELOG.md` 현재 상태 줄·`HANDOFF.md` 지금 상태·`ORCHESTRATION.md`·`README.md`가 "v0.2.3 후보,
  교차검증 대기"를 같은 말로 하는지. 서명 뒤 작성자가 `[Unreleased]` → `[0.2.3] - 날짜`로 바꾸는 릴리스 커밋을 사용자가
  만들 때 CHANGELOG 릴리스 규칙 2번 순서에 맞는지.

## 3. 작성자가 이미 아는 약점 (다시 찾을 필요 없음)

- 교훈의 근거 운행은 **PJT06 1회**다. 수치(tester 호출당 170~230초·7~9만 토큰, 독립 검증 ~98K)는 서브에이전트 보고값이며
  "측정의 한계" 항목대로 참고값이다.
- 반박 6/6은 두 운행 합계 6건이라는 뜻이고 통계가 아니다.
- `smoke-round`는 PJT06에서 **사후에** 추출한 절차다 — 스킬 자체로는 아직 한 번도 실행되지 않았다(절차는 실행됐고
  파일 형태만 새롭다). 다음 운행이 첫 시험.
- 프로젝트 쪽 설치본(`embepjt`의 하네스 파일)은 교차검증·태그 뒤에 재동기화한다 — 그때까지 구판이다.
- `DESIGN_NOTES.md` B6(TECH_SPEC 상한)는 등재만 했고 도입은 다음 프로젝트에서 판단한다.
- 10-28 "다음 릴리스로 넘긴 것" 목록(hooks `agent_type`, tester 네이티브 미노출 원인, `file_path` 차단 재검증,
  WebFetch 길이)은 이번에도 다루지 않았다.

## 4. 앵커

| 대상 | 위치 |
|---|---|
| 변경 전체 | `git diff` (작업트리, 미커밋), `git status --short` |
| 변경 요약 | `CHANGELOG.md` `[Unreleased]` "### 변경됨 (2026-11-02, PJT06 JETANK 운행 교훈 …)" |
| 경위 | 하네스 `RUN_LOG.md` 2026-11-02 항목(마지막), PJT06 `C:/Users/SSAFY/Desktop/lecture/due/embep/embepjt/RUN_LOG.md` 2026-10-30~11-02 항목, 같은 폴더 `DECISIONS.md` 절차-D4·D5, 설계-D7·D8 |
| 공식 문서 | skills: https://code.claude.com/docs/en/skills · sub-agents: https://code.claude.com/docs/en/sub-agents · permissions: https://code.claude.com/docs/en/permissions · memory/CLAUDE.md: https://code.claude.com/docs/en/memory · best practices: https://code.claude.com/docs/en/best-practices ("Put team procedures in skills", "Keep CLAUDE.md short") |
| 검증 방법론 | `ORCHESTRATION.md` "알려진 한계" — 공식 문서 인용의 검증 방법 5줄(잘림·전체 길이 기록, "없음"은 전수 확인, 같은 도구는 독립 검증이 아니다) |

## 5. 절차 상기

- 검토자는 **r1-review**를 쓴다(`reviews/2026-11-02-unreleased-r1-review.md`, 이 폴더 파일들과 같은 CRLF).
  작성자는 **r2-response**(응답 + 적용), 검토자는 **r3-signoff**(또는 이견이 남으면 r3-amendment → r4-signoff).
  3번째 문서부터 새 논증 금지. 서명 뒤 새 사실은 다음 릴리스로.
- 보고 형식: `[수정 필요 / 확인 권장 / 정보] 파일:절 — 무엇이 문제인가 — 공식 근거(URL·인용) — 제안` 한 줄씩,
  마지막에 심각도별 집계. 문제가 없는 축(A~F)도 "이상 없음"으로 한 줄.
- 검토자는 파일을 **생성만** 한다(r1). 하네스의 다른 파일은 수정하지 않는다. 적용은 작성자 세션이 r2에서 한다.
- 공식 문서 인용 시 위 검증 방법론을 따른다. 사용자에게 보고할 때는 결론만, 비용(턴·시간)은 수치로.
