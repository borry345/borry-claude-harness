# 릴리스 교차검증 r2-response — `[Unreleased]` 2026-11-02 PJT06 운행 교훈 (v0.2.3 후보)

**작성**: 2026-11-02, 변경을 만든 쪽(PJT06 `embepjt` PM 세션). **4문서 중 2번째.**
**선행**: `r0-request.md`(요청서), `r1-review.md`(검토, 수정 필요 5 / 확인 권장 6 / 정보 13).
**성격**: 응답 + **적용**. 아래 적용 단위 U1~U11은 이 문서를 쓰는 턴에 작업트리에 반영했다(커밋 전). 검토자는 작업트리 `git diff`로 직접 확인하고 **r3-signoff**를 쓴다(이견이 남으면 r3-amendment → r4-signoff). 3번째 문서부터 새 논증 금지.
**검토자 문서**: r1은 개행 포함 어떤 글자도 고치지 않았다(이미 CRLF).

---

## 0. 작성자의 재검증 (검토자 보고를 그대로 믿지 않는다)

| r1 주장 | 작성자 확인 | 결과 |
|---|---|---|
| C — 공식 sub-agents가 "compaction 뒤 transcript 유지, ID로 재개"를 적는다 | 작성자 세션이 **따로** `curl -sL …/sub-agents.md` → 116,225B(검토자와 같은 크기). 1154행 `agent-{agentId}.jsonl`, 1158행 "subagent transcripts are unaffected", 1168행 "since its last compaction … look for that name in the `agent-{agentId}.meta.json`", 1170행 "After one message by ID, the subagent's name works again" | **맞다.** 다른 세션·같은 도구(curl)라 "두 세션"이지 "두 수단"은 아님을 적어 둔다 |
| F3 — 옛 인용 두 문장 부재, 현재 문장 세 개 | 같은 원문 grep: "removes the Agent tool" 0, `run_in_background` 0, "ask for the foreground" 0. 현재 문장 919행(링크 괄호가 끼어 "which is [on by default](…)" — 글자 빼고 재검색으로 확인), 1060행, 1274행 실재 | **맞다** |
| G1 — 예산 힌트 수치가 기록과 다름 | PJT06 `RUN_LOG.md` 92행 G6 110초·73,285 / 94행 G4 162초·97,952 / 114행 G7 227초·73,580·도구 13회. 170초는 128행 구현자 #33, 25회는 113행 "예산 힌트 도구 25회" | **맞다 — 작성자 오류** |
| G2 — 반박 사례는 #25가 아니라 #20 | 75~76행 "#20(SendMessage 재개) … `command={"1": 각도, …}` dict … **구현자가 옳고 PM 지시가 틀림**" | **맞다 — 작성자 오기** |
| B — 가드 재현 | 검토자가 다른 세션·다른 저장소에서 exit 2 / 첫 커밋 뒤 exit 0 재현 | 작성자 실측과 일치 |
| G4 — 하네스 RUN_LOG "미확인 1" | PJT06 137·143행: 미실시 2(F608-11·F605-15) + 환경상 불가 1(F605-8) | **맞다 — 작성자 오기**, append-only라 다음 RUN_LOG 항목에서 정정 |

---

## 1. 수정 필요 5건 — 전건 수용·적용

| # | r1 | 판정 | 적용 단위 |
|---|---|---|---|
| C | "압축 뒤 재개 불가"는 공식과 방향이 다르다 | **수용.** 관측("목록에 안 보였다")을 단정으로 적은 것이 작성자 오류. 결정(압축 전에 끝내기 / 새 에이전트 브리핑)은 유지, "ID로 재개"는 미실측으로 추가 | **U1** `ORCHESTRATION.md` "압축을 쓸 때", `dispatch-implementer` "디스패치 후", `CHANGELOG.md` 11-02 절 — 세 곳 같은 뜻의 문장 |
| F1 | HANDOFF 27 "미시험, 태그 보류" vs 28 "시험 통과" | **수용** | **U2** HANDOFF 27 괄호 → "(2026-11-02 PJT06 운행으로 **시험 통과** — 교차검증 서명 뒤 `v0.2.3`)" |
| F2 | ORCHESTRATION 21 "PM은 테스트를 직접 돌리지 않는다" vs 새 규칙 "PM이 3회 돈다" | **수용.** 검토자 제안 문구 그대로 | **U3** ORCHESTRATION 21에 예외 한 구절("판정 목적의 전체 테스트 스위트 재현 실행 … 결과를 바꾸는 실행이 아니라 읽는 실행") |
| F3 | fork mode 인용이 현재 페이지에 없음, HANDOFF가 이번 검토에 예약했는데 요청서에서 빠짐 | **수용.** 요청서 누락은 작성자 절차 공백(r0를 쓸 때 HANDOFF 31행을 읽지 않았다). "다음 릴리스 재이월"이 아니라 **이번에 교체** — 검토자가 현재 문장 세 개를 옮겨 두어 교체만 하면 되고, 틀린 인용을 태그에 싣는 쪽이 더 나쁘다 | **U4** ORCHESTRATION fork mode 항목의 인용 두 문장 → 919·1274·1060행 현재 문장(원문 크기·두 세션 명시), "v2.1.302부터 `-p`·SDK도 기본 ON"으로 10-20 미확정 종결, 관찰법에 "공식 문구 없음 — 관측(10-20·11-02 두 세션)". HANDOFF 31 예약 문구 → "11-02 r1 F3에서 정정". CHANGELOG `[Unreleased]`에 "수정됨 (사실 오류, 2026-11-02 r1 F3)" 항목 신설 — 10-16 "추가됨"의 서술은 역사 기록으로 두고 고치지 않음(릴리스 규칙 5번의 취지) |
| G1 | 예산 힌트 수치가 기록과 다름 | **수용 — 작성자 오류** | **U5** ORCHESTRATION 271 → "기록 3건 G4·G6·G7: 호출당 110~230초·토큰 7.3~9.8만, 도구 호출은 1건 기록(13회)". CHANGELOG 같은 수치 |

## 2. 확인 권장 6건 — 판정

| # | r1 | 판정 | 적용 단위 |
|---|---|---|---|
| A | `smoke-round` §1에 `.scratch/` gitignore 확인 줄 | **수용** | **U7** §1 첫 항목 "`git check-ignore -v .scratch/` … 설치 스크립트는 `.gitignore`를 복사하지 않는다" |
| B③ | `.gitattributes` 불필요(색인 LF 측정) | **수용.** 측정 결과를 CHANGELOG "넘긴 것"에 붙여 재측정 방지 | **U8** CHANGELOG 해당 구절 |
| E | 검토 절차의 스킬화(`release-review`)는 다음 릴리스 후보로 등재, `CLAUDE_CODE_ENTRYPOINT` 문서 밖 단서 | **수용.** 이번 릴리스에서 139행은 그대로(새 논증 없음). 단서는 한 괄호 | **U9** `DESIGN_NOTES.md` B5에 2026-11-02 추가 문단(`release-review` 후보), ORCHESTRATION 139 괄호(`CLAUDECODE`는 공식, `CLAUDE_CODE_ENTRYPOINT`는 문서 밖, 공식은 `CLAUDE_CODE_CHILD_SESSION`·`CLAUDE_CODE_FORCE_SESSION_PERSISTENCE`; `-p`에서 프로젝트 allow "Not used") |
| F4 | 릴리스 규칙 "시험"의 범위 명문화 또는 사용자 결정 | **PM 기본값으로 명문화**(검토자 제안 문구, v0.2.2 선례 쪽). 규칙 문서의 변경이므로 **사용자 확인 대상**으로 RUN_LOG·사용자 보고에 올린다 — 반대면 되돌리고 교훈 9건을 다음 `[Unreleased]`로 미룬다 | **U10** CHANGELOG 릴리스 규칙 2번 끝에 두 문장(문서·스킬·정의 변경 = 그 운행이 시험 / 스크립트·설정 변경 = 작성자 + 검토자 재현 기록 필요). 이번 `checkpoint-commit.sh` 가드는 작성자 실측 + r1 §2-B 재현으로 조건 충족 |
| F5 | 서명 뒤 `[Unreleased]` → `[0.2.3]` 주체와 커밋 단계 | **PM 결정**: r3 서명 뒤 **작성자 세션**이 제목·현재 상태 줄을 바꾸고, 사용자가 **릴리스 커밋 1개**(미커밋 전부 + reviews r0~r3) + 태그 + 푸시. 규칙 2번의 "수정 커밋(있다면)"을 생략하는 형태로 규칙 안 | **U11** RUN_LOG 다음 항목에 한 줄(이 문서를 쓰는 턴에 기록) |
| G2 | "#25" → "#20" | **수용 — 작성자 오기** | **U6** ORCHESTRATION·dispatch-implementer·CHANGELOG 3곳 |

## 3. 정보 13건 — 기록만

- A(규격 일치·spec-kit 비유), B(재현·allow 정합), D(git 의미론·20행 `main` 잔존은 PJT5 사례 서술이라 유지), E(613행·`CLAUDE_CODE_ENTRYPOINT` → U9에 반영), G3(사용자 인용은 PJT06 RUN_LOG 73행의 의역 — 교훈 근거는 충분, 문구는 이 세션의 대화 원문이며 RUN_LOG에는 없음을 인정), G4(→ RUN_LOG 다음 항목에서 정정), G5·G6·G7(이상 없음). 적용 없음.

---

## 4. 적용 단위 요약 (검토자 확인용 — `git diff`로 대조)

| U | 파일 | 무엇 |
|---|---|---|
| U1 | `ORCHESTRATION.md` "압축을 쓸 때" / `.claude/skills/dispatch-implementer/SKILL.md` "디스패치 후" / `CHANGELOG.md` 11-02 절 | "재개 불가" → "ID·이름이 PM 컨텍스트에서 사라짐(관측) + 공식은 ID 재개 가능(미실측)" |
| U2 | `HANDOFF.md` 27 | "미시험, 태그 보류" → "시험 통과 — 서명 뒤 v0.2.3" |
| U3 | `ORCHESTRATION.md` 21 | PM 직접 실행 금지의 예외 한 구절 |
| U4 | `ORCHESTRATION.md` fork mode 항목 / `HANDOFF.md` 31 / `CHANGELOG.md` "수정됨 (사실 오류, 2026-11-02 r1 F3)" | 인용 교체·관측 명시·예약 문구 정리 |
| U5 | `ORCHESTRATION.md` 271 / `CHANGELOG.md` | 예산 힌트 수치 → 기록 3건 |
| U6 | `ORCHESTRATION.md` / `dispatch-implementer` / `CHANGELOG.md` | #25 → #20 |
| U7 | `.claude/skills/smoke-round/SKILL.md` §1 | `.scratch/` gitignore 확인 줄 |
| U8 | `CHANGELOG.md` "넘긴 것" | `.gitattributes` 측정 결과 |
| U9 | `DESIGN_NOTES.md` B5 / `ORCHESTRATION.md` 139 | `release-review` 후보 / 환경변수·allow 단서 |
| U10 | `CHANGELOG.md` 릴리스 규칙 2번 | "시험"의 범위(사용자 확인 대상) |
| U11 | 하네스 `RUN_LOG.md` 2026-11-02 항목 | F5 주체·커밋 단계, G4 정정, 작성자 오류 5건 |

CHANGELOG 11-02 절에는 r1 반영 요약("2026-11-02 릴리스 교차검증 r1 반영")도 넣었다. 적용 뒤 변경 파일 전부 CRLF 바이트 검사(홀로 LF 0, 이중 CR 0) — 결과는 RUN_LOG 항목에.

## 5. 작성자가 인정하는 것

- 이번 r1에서 밝혀진 작성자 오류 5건(F3 요청서 누락, G1 수치 혼합, G2 번호 오기, G4 집계 오기, C 단정)은 전부 **작성자가 자기 기록을 다시 읽지 않고 기억으로 썼기 때문**이다. 다음 r0부터 "HANDOFF가 다음 검토에 예약한 항목"을 §1에 먼저 옮기는 줄을 요청서 골격에 넣는다(E의 `release-review` 스킬 후보 내용으로 등재).
- 서명 뒤 새 사실은 다음 릴리스로(4문서 규칙).

## 6. 검토자에게

r3는 **서명**(U1~U11 확인, 이견 없음) 또는 **amendment**(이견 항목만, 새 논증 없이)다. 확인은 `git diff`와 이 문서의 §4 표 대조로 충분하고, 공식 문서 재질의는 U1·U4의 인용 문장이 r1 §2-C·F3와 같은지만 보면 된다.
