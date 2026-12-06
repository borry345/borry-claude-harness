# 릴리스 교차검증 r1 검토 — 태그 `v0.2.3` 이후 커밋 74개

**작성**: 검토자 세션(변경을 만들지 않은 PM 세션, 2026-12-06, Claude Code 2.1.337, 모델 Opus 5.5).
**입력**: [r0 요청서](2026-12-06-unreleased-r0-request.md). 사용자가 이 세션에서 `/doctor prompt-audit`과 함께 요청서를 가리켰다. 그래서 요청서 3절 1~13항의 검토(1~4절)와 prompt-audit 결과(5절)를 이 파일 하나에 담는다.
**범위**: `v0.2.3..9dd4f12`(74개). 작업 트리 HEAD는 `8243247`이고 `9dd4f12`와의 차이는 요청서 파일 하나다. 다른 파일은 고치지 않았다.

## 0. 요약

- **푸시 전 수정 필요 2건**: (P1) 인수인계 쪽지를 체크포인트 스크립트로 커밋하라는 지시가 커밋 승인 규칙을 우회한다. (P2) 린트 `--strict`가 `open-items`의 기록 파일 때문에 이 플러그인을 쓰는 모든 세션에서 실패한다.
- **수정 권장 20건 남짓**: 가장 무거운 것은 `claude-code-facts` 스킬의 낡은 사실들(이 스킬은 "여기 있는 것만 사실로 적는다"는 근거 자료라 낡으면 지시서로 번진다), "백그라운드에서는 ask가 거부된다"는 문장(공식 문서와 반대), 옮기다 사라진 규칙 셋, `SPEC §2 상태` 칸의 소유 충돌이다.
- **요청서 자체**: 1절의 "근거는 커밋 메시지의 '왜'에 적힌 것만 옮겼다"는 사실이 아니다. 74개 중 40개 메시지에 "왜" 줄이 없다(재현함). 5절의 플러그인 시험 명령은 공식 문서에 있다.
- 시험 4종과 플러그인 시험은 요청서의 기대값대로 재현됐다.

### 검토 방법과 한계

- 저장소 조사 4건(Explore, opus)과 공식 문서 대조 3건(claude-code-guide, opus)을 하위 에이전트에 맡기고, 판정에 쓰는 주장은 검토자가 다시 확인했다. 확인 방법은 각 항목에 적는다.
- **공식 문서 인용은 두 수단으로 확인했다.** 하위 에이전트는 WebFetch로, 검토자는 `curl`로 같은 페이지의 `.md` 원문(`https://code.claude.com/docs/en/<페이지>.md`)을 받아 `grep -F`로 문장을 찾았다. 아래에 "(curl 확인)"이라고 적은 인용은 원문에 글자 그대로 있다. 그렇게 적지 않은 인용은 하위 에이전트 한 쪽의 확인이다(`claude-code-facts` 스킬 "상대의 동의는 증거가 아니다").
- 받은 문서: permissions, permission-modes, hooks, headless, sub-agents, tools-reference, settings, env-vars, error-reference, plugins/{manifest-reference, marketplace-reference, cli-reference, loading}, plugins/mods/{overview, api, events, reference, admin, test}. WebFetch는 100,000자에서 자르므로 hooks·sub-agents·permission-modes·env-vars는 구간으로 나눠 받았고, 일부 구간은 요약으로만 받았다. 요약 구간에서 "못 찾음"은 "미확정"으로 적었다.
- `HANDOFF.md`·`INCIDENTS.md`·`RUN_LOG.md`는 읽지 않았다. 하위 에이전트 둘이 검색 결과에 섞여 나온 `INCIDENTS.md`의 한 줄을 봤다고 보고했고, 그 줄은 근거로 쓰지 않았다. 사고 번호(#3·#5)는 세션 시작 알림에 나온 제목만 쓴다.
- 대화형 세션의 승인 창, 백그라운드 하위 에이전트의 실제 동작, 조직 관리 환경은 이번에도 재지 않았다.

## 1. 검사 재현 (요청서 5절)

저장소 루트에서 실행했다. 출력은 저장소 밖 스크래치에 두었다.

| 명령 | 기대 | 결과 |
|---|---|---|
| `python scripts/test-harness-hook.py -j 4` | `2269 passed, 0 failed` | `2269 passed, 0 failed` (일치) |
| `python scripts/test-handoff.py` | 134건 | `134 passed, 0 failed` (일치) |
| `python scripts/test-incidents.py` | 140건 | `140 passed, 0 failed` (일치, "skip: repository INCIDENTS.md is no longer the old format" 한 줄) |
| `python scripts/test-split-doc.py` | 45건 | `45 passed, 0 failed` (일치) |
| `PYTHONIOENCODING=utf-8 python scripts/lint-harness.py --strict` | `ERROR 0`, `BUDGET 0` | **`ERROR 1건`, `BUDGET 0건`, 종료 1** — 아래 P2 |
| `claude plugin test plugins/open-items` | 105건 | `105 pass, 0 fail` (일치) |
| `claude plugin validate plugins/open-items`, `claude plugin validate .` | (요청서에 없음) | 둘 다 `Validation passed`. 앞의 것은 README에 마켓플레이스 설치 줄이 없다는 안내 한 줄 |

플러그인 시험 명령은 공식 문서에 있다: "The `[directory]` is the mod's directory, defaulting to the current directory. The command runs every file under it whose name ends in `.test.ts` or `.test.tsx`" — https://code.claude.com/docs/en/plugins/cli-reference . 같은 명령이 `git show a71792b:plugins/doc-gate/README.md`의 43행에도 있었다(4e67dd5가 지움). 요청서 5절의 "저장소 문서에서도 못 찾음"은 지운 파일까지 치면 정확하지 않다.

## 2. 지적

심각도는 **푸시 전 수정 필요 / 수정 권장 / 참고**. 번호는 이 문서 안에서만 쓴다.

### 푸시 전 수정 필요

**P1. 인수인계 쪽지를 체크포인트 스크립트로 커밋하라는 지시** (3절 8항)
- 근거: `.claude/skills/handoff-writing/SKILL.md:46` "`scripts/checkpoint-commit.sh`로 커밋한다." 이 스크립트는 `.claude/settings.json:34-38`의 `allow`에 있어 승인 없이 돌고, `scripts/checkpoint-commit.sh:23`이 `git add -A`를 한다.
- 맞서는 곳: `scripts/checkpoint-commit.sh:2-5`("'의미있는' 커밋/태그는 이 스크립트를 쓰지 않고, PM이 사용자와 상의한 뒤 직접 `git commit`"), `README.md:264`, `.claude/skills/dispatch-implementer/SKILL.md:169-173`. b35032c 메시지에는 이렇게 정한 이유가 없다.
- 결과: PM이 승인 창 없이 커밋한다. 열린 사고 #5("PM이 승인 없이 직접 고치거나 커밋함", 세션 시작 알림 기준 2회)와 같은 꼴을 지시가 시킨다. 또 `git add -A`가 쪽지의 "커밋 안 된 작업"에 적은 파일까지 담아, 쪽지가 쓰자마자 틀린 말이 된다.
- 제안: 3단계를 빼거나 "`git add HANDOFF.md` 뒤 `git commit`(승인 창)"으로 바꾼다. 쪽지를 커밋할지 자체를 사용자가 정한다면 "커밋할지 사용자에게 묻는다"로 쓴다.

**P2. 린트 `--strict`가 `open-items` 기록 파일을 허용 목록 밖 md로 잡는다** (요청서 5절, 3절 6항)
- 재현: 이 세션에서 `open_items`를 쓴 뒤 린트를 돌리자 `[ERROR] 1건 — OPEN_ITEMS/2026-12-06-e60fdf23.md: 허용 목록 밖의 md 파일이다`, 종료 1. 같은 세션에서 계획을 다시 세우자 `OPEN_ITEMS/history/2026-12-06-e60fdf23.md`가 더해져 2건이 됐다.
- 원인: `scripts/lint-harness.py:438-456`의 `check_placement`가 `os.walk(".")`로 디스크 전체를 훑고, `SKIP_DIRS`(`:58`)는 `.git`·`node_modules`·`.scratch`뿐이다. `OPEN_ITEMS/`는 `.gitignore:25`로 git에서 빠져 있지만 린트는 `.gitignore`를 보지 않는다. 작성 쪽의 `ERROR 0`은 기록 파일이 없던 때의 값으로 보인다.
- 결과: `release-review` 스킬 5단계가 시키는 린트가 이 플러그인을 쓰는 모든 세션에서 실패한다. 사람은 이 ERROR를 무시하는 습관이 들고, 진짜 오류가 같은 줄에 묻힌다.
- 제안: `SKIP_DIRS`에 `OPEN_ITEMS`와 `logs`를 더하거나, 추적 파일(`git ls-files`)만 보게 한다. 시험에 "무시된 폴더의 md는 잡지 않는다" 한 건을 더한다.

### 수정 권장

**R1. `claude-code-facts` 스킬의 낡은 사실** (3절 7항, 수치: 진술 약 45개 중 34개 대조, 표본)
이 스킬은 10행에서 "여기에 있는 것만 사실로 적는다"고 정한다. 그래서 낡은 진술은 하위 에이전트의 지시서에 사실로 옮겨진다.
- `:74` PowerShell 설명이 코드와 다르다. "HANDOFF.md·옛 RUN_LOG.md·INCIDENTS.md의 내용을 보는 명령만 판정한다 … `Set-Content`·`Out-File` … 판정하지 못한다"고 적지만, 155802e 뒤의 코드는 보호 이름이 든 명령 가운데 읽기가 아닌 것을 막는다(`scripts/harness_hook/docs_rules.py:239` `powershell_verdict`, `scripts/harness_hook/shell.py:568` `parse_powershell`, `scripts/harness-hook.py:30` 머리 주석). 같은 줄에 문서의 조건 둘이 빠졌다: 기본으로 켜지는 것은 계정 종류에 따른다("the tool is on by default for claude.ai and Console accounts", curl 확인), 범위를 정한 `PowerShell(...)` 규칙을 두는 것도 켜는 방법이다 — https://code.claude.com/docs/en/tools-reference
- `:71` 실측 예시의 `CODING_GUIDE.md`는 이제 없는 파일이다(지금은 `coding-guide` 스킬). 판정 내용은 문서와 맞다.
- `:56` "문서는 이 API를 초기 공개라고 적는다"는 지금 문서와 다르다: "Mods are on by default"(curl 확인) — https://code.claude.com/docs/en/plugins/mods/overview
- `:55` "훅의 차단은 권한 규칙보다 먼저 평가된다"는 문서가 뒷받침한다: "A blocking hook also takes precedence over allow rules"(curl 확인) — https://code.claude.com/docs/en/permissions . 다만 같은 페이지의 예외(관리 설정이 없는 환경에서 mod가 훅의 차단과 일부 deny를 넘을 수 있다)가 빠졌다. 지금 플러그인은 `tool.check`를 쓰지 않아 해당하지 않는다.
- 문서 인용인데 지금 문서에 그 문장이 없는 것: `:17` "guarantees the subagent runs for one task"(sub-agents에 0건, curl 확인), `:63` "accepts the rule but never consults it, and warns at startup"(permissions에 0건, curl 확인. 지금 문장은 "It accepts a rule with a path other than `*` for one of the tools below but doesn't match a read, search, or edit against it", curl 확인), `:61`의 샌드박스 인용.
- `:19` 백그라운드 서브에이전트의 도구 목록에 `ListPlugins`·`ListSkills`·`SearchPlugins`·`SearchSkills`·`REPL`이 빠졌다(sub-agents, 하위 에이전트 확인).
- `:35` "`run_in_background` 파라미터가 있으면 fork mode가 꺼진 것"에는 문서상 반례가 있다: `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`가 그 파라미터를 없앤다(env-vars, 하위 에이전트 확인).
- `:64` "승인 창에 '이 세션 동안 허용'이 없다"는 문서 문장이 아니라 화면 관측이다. 문서는 일반 조건만 적는다("Claude Code offers those options only when the prompt can show you everything they would allow", permissions, 하위 에이전트 확인). 출처를 "관측"으로, 버전을 붙인다.
- 버전·날짜가 빠진 실측: `:25-27`, `:30`(버전만), `:35`, `:48`, `:53`, `:68`(둘 다 없음).
- 제안: 위 줄을 고치고, 고친 진술마다 확인 날짜·버전을 붙인다. 아래 5절의 diff가 `:71`·`:74`·`:56`을 담는다.

**R2. "승인 창이 없는 실행(백그라운드)에서는 ask가 거부된다"는 문장이 공식 문서와 반대다** (3절 2항, 11항)
- 문서: "When a background subagent reaches a tool call that needs permission, Claude Code surfaces the prompt in your main session and names the subagent that is asking. Approve to let the subagent continue, or press Esc to deny that one tool call without stopping the subagent."(curl 확인) — https://code.claude.com/docs/en/sub-agents
- 어긋나는 곳: `.claude/skills/handoff-writing/SKILL.md:48`("`-p`·백그라운드"), 9dd4f12 커밋 메시지, 요청서 3절 2항·11항. 맞게 쓴 곳: `.claude/hook-messages.md`의 해당 절과 `README.md:267`은 "(-p)"만 적는다.
- `-p`에서 거부되는 것은 문서와 맞다: "In a Manual mode `claude -p` run, a call that needs approval is denied unless something approves it" — https://code.claude.com/docs/en/headless (하위 에이전트 확인).
- 영향: 11항의 "훅 코드 보호의 대가"를 실제보다 크게 본 셈이다. 백그라운드 하위 에이전트도 주 세션의 승인으로 보호 파일을 고칠 수 있다(대화형에서 실측 필요).
- 제안: handoff-writing:48에서 "·백그라운드"를 뺀다. 백그라운드 **세션**(`--bg`)의 처리는 문서에서 찾지 못했으니 미확정으로 둔다.

**R3. 옮기다 사라진 규칙 셋** (3절 1항, 전수 약 200문장 대조)
- **PM 레벨 하드 상한**: `v0.2.3:ORCHESTRATION.md:222-225`("같은 기능·에이전트를 N회 넘게 부르면 PM이 멈추고 사용자에게 판단을 요청한다")가 f046818에서 줄고 0d8132d에서 지워졌다. 대신 82baa0f의 "4회차 알림" 훅이 맡았는데, 8273229가 그 훅을 지우면서 규칙 문장은 되살리지 않았다. 지금 `.claude/skills/release-review/SKILL.md:78`의 "(PM 레벨 하드 상한과 같은 논리 — …)"는 가리키는 대상이 없다(검토자 grep으로 확인: 저장소에서 "하드 상한"은 이 한 곳뿐). `CLAUDE.md`의 "3회 연속 실패"는 같은 기능의 FAIL만 다루고 "사용자에게 묻는다"는 말이 없다.
- **같은 호출 2회 실패 뒤 멈춤**이 훅으로 옮겨지며 좁아졌다. `scripts/harness_hook/common.py:79` `GUARDED_TOOLS = ("Read", "Grep", "Glob", "Bash", "PowerShell")`이라 `Edit`·`Write` 실패는 세지 않는다. `call_key`(`:191-194`)가 입력 전체의 해시라 입력을 조금 바꾼 재시도는 막지 않는다(검토자 확인). 옛 `tester.md:62`는 바꾼 재시도("third variation")도 금했다. 82baa0f는 같은 문장을 정의에서 뺐다.
- **"코드를 다시 올렸으면 프로세스를 재시작한다"**(a36bc26이 밝힌 미이전): 지금 어디에도 없다(검토자 grep 확인).
- 제안: ① `CLAUDE.md` "루프/폭주 방지 정책"에 "같은 대상이 상한을 넘으면 멈추고 사용자에게 묻는다"를 한 줄로 되살리거나, release-review:78의 괄호를 지운다. ② tester.md에 "입력을 바꾼 재시도도 같은 실패로 센다" 한 줄, 또는 훅의 범위를 `claude-code-facts`·README에 한계로 적는다. ③ 재시작 문장은 `pm-session` 종료 점검 3번에 한 줄.

**R4. Bash 권한 규칙은 PowerShell 도구를 막지 않는다** (3절 2항)
- 문서: "a `Bash` rule doesn't restrict the PowerShell tool, which has its own permission rules"(curl 확인) — https://code.claude.com/docs/en/tools-reference
- 지금은 `settings.json`의 `Bash(git push --force:*)` deny 때문에 Git Bash가 있는 Windows에서 PowerShell 도구가 꺼져 있다("denying Bash also turns the PowerShell tool off", curl 확인). 이 검토 세션의 도구 목록에도 PowerShell 도구는 없었다. (권한·훅 대조 에이전트는 환경 표시의 "Shell: PowerShell"을 보고 이 세션에서 켜져 있다고 보고했으나, 그 표시는 기본 셸이고 도구 목록에는 없다. 그 부분은 받아들이지 않았다.)
- 그러나 사용자가 `CLAUDE_CODE_USE_POWERSHELL_TOOL=1`을 주거나 계정 종류가 달라 PowerShell 도구가 켜지면, 강제 푸시 거부와 `git commit`·`push`·`reset`·`npm install` 등의 승인 규칙이 PowerShell 쪽에서 통째로 빠진다. 훅의 PowerShell 판정(`modes.py:220-231`)은 지시 문서·훅 코드만 본다.
- 제안: 이 사실을 `claude-code-facts:74`에 적는다. `PowerShell(...)` 규칙을 나란히 둘지는 사용자 결정이다(두면 PowerShell 도구가 켜진 채 남는다).

**R5. `SPEC §2 상태` 칸의 소유가 충돌한다** (3절 9항)
- 쓰라는 곳: `.claude/skills/tester-round/SKILL.md:25`(독립 검증을 켠 사유), `.claude/skills/spec-writing/SKILL.md:29`(알려진 한계), `.claude/skills/pm-session/SKILL.md:38`(영구 기록은 SPEC §2 상태뿐), `.claude/agents/team-lead.md:47`(per-feature checklist).
- 맞서는 곳: `CLAUDE.md` "한 파일에는 소유자가 하나다", `.claude/skills/project-docs/SKILL.md:27`(SPEC.md는 spec-writer 전용), `.claude/agents/spec-writer.md:84`("does NOT track implementation/test status"). spec-writer의 출력 양식(`:63-66`)에는 §2에 "상태" 칸이 없다.
- 영향: DECISIONS.md·RUN_LOG를 걷은 뒤 한계와 사유가 갈 자리가, 누가 어떤 형식으로 쓰는지 정해지지 않은 칸이 됐다.
- 제안: 소유자를 하나로 정한다(예: team-lead가 상태 칸을 쓰고 spec-writer 양식에 칸을 둔다). 사용자 결정 사항이다.

**R6. 요청서 1절의 근거 문장이 사실과 다르다** (3절 12항)
- 요청서: "근거는 커밋 메시지의 '왜'에 적힌 것만 옮겼다." 검토자 재현: `v0.2.3..9dd4f12` 74개 가운데 "왜"로 시작하는 줄이 없는 메시지가 40개다. 예: f8da53e(본문은 트레일러뿐), bd787a5(본문이 "CHANGELOG와 검토 요청서에는 앞 커밋의 항목도 함께 들어 있다" 한 줄).
- 이 40개의 이유는 `git show b35032c:CHANGELOG.md`의 `[Unreleased]`에 있다(필요성 조사 에이전트 확인). 표의 날짜 범위 일부(A·D·F·G1·M)도 메시지가 아니라 커밋 날짜나 CHANGELOG에서 왔다.
- N(split-doc.py)의 근거는 저장소에 있다: `b35032c:CHANGELOG.md` 155행 근처("분할은 두 프로젝트에서 손으로 두 번 했는데 … 방법이 하네스에 들어오지 않았고"), 그리고 v0.2.3 project-docs의 "두 번째 적용 때 스킬로 뺀다". 근거 판정은 "충분"이다.
- 제안: 다음 요청서부터 칸마다 출처(메시지 / `b35032c:CHANGELOG.md:행`)를 적는다. 이 요청서는 고치지 않아도 된다(한 시점의 기록).

**R7. 사고 대기열의 정의와 "수동 확인 FAIL"이 어긋난다** (3절 9항)
- `.claude/skills/incidents/SKILL.md:8`은 대기열을 "장치로 옮기지 못한 실수만"이라고 정의하는데, 같은 파일 `:12`와 `pm-session/SKILL.md:38`은 수동 확인에서 나온 FAIL(제품 결함)도 적으라고 한다. 제품 결함은 "장치로 옮기면 지운다"는 수명 주기에 맞지 않고 SPEC 상태와 겹친다.
- 제안: FAIL은 R5에서 정한 상태 칸으로 보내고, 대기열에는 "그 FAIL을 놓친 절차"만 적는다.

**R8. 훅이 보여 주는 문서 역할 문구가 낡았다** (3절 8항)
- `scripts/harness_hook/modes.py:19` `"HANDOFF.md": "새 세션이 가장 먼저 읽는 인수인계"`. 이 문구는 md-guard 문구의 역할 목록(`{roles}`)으로 모델에게 그대로 보인다. 44a18c0 뒤의 설계는 "알림이 있을 때 승인 받고 읽는다"(`README.md:122`, `pm-session/SKILL.md:28`)다.
- 같은 목록의 `:20` `DESIGN_NOTES.md`(59625d9가 밝힌 것)도 함께 본다.

**R9. 지시 문서의 다른 낡은 문장** (3절 8항)
- `.claude/agents/doc-writer.md:3` description이 "decision logs, … agent handoff notes"를 적는다. 결정 기록 문서는 3680a6e에서 없어졌고, `HANDOFF.md`는 하위 에이전트가 읽지도 못한다. description은 라우팅에 쓰이므로 잘못된 위임을 부를 수 있다.
- `.claude/skills/dispatch-implementer/SKILL.md:71` "시크릿 파일 열람 금지. 가능하면 `settings.json`의 `deny`로도 막는다 — 산문은 강제가 아니다." 37ef32c 뒤로는 훅이 PM과 하위 에이전트 모두를 막는다.
- `.claude/skills/project-docs/SKILL.md:32` "`CLAUDE.md`, `HANDOFF.md` | PM | 하네스 루트에만"은 설치기(`scripts/install-into-project.sh:12`, `README.md:39-40`)가 두 파일을 프로젝트 루트에 두는 것과 맞지 않는다.
- `DESIGN_NOTES.md:218-220`(B8)이 지운 `doc-gate`와 거부 규칙을 현재 장치로 적는다. `:162-163`(B4)은 기획 문서 검토자를 아직 `general-purpose`라 적는다(지금은 `plan-reviewer`). `:12-14`와 `:209`는 더 쓰지 않는 `RUN_LOG.md`를 운영 규칙과 신호로 쓴다.
- `.claude/skills/handoff-writing/SKILL.md:50` "다 쓴 쪽지는 … `clear`로 비운다"는 방금 작성을 마친 쪽지로 읽힐 수 있다. `pm-session/SKILL.md:28`의 "읽고 이어받았거나 쪽지가 낡아 맞지 않으면"과 맞춘다.

**R10. 보호 경로 검사의 한쪽 방향만 린트가 본다** (3절 10항)
- `PROTECTED_DOCS`(`docs_rules.py:12-17`) 9항목과 `settings.json:23-32`의 `Edit(...)` ask 9개는 전수로 맞는다(이상 없음).
- 린트(`lint-harness.py:499-518`)는 목록 → 규칙만 본다. ask에 `Edit(X)`를 새로 넣고 목록에 안 넣으면 조용히 통과하고, 그러면 셸 쓰기가 막히지 않는다(155802e가 스스로 밝힘). 같은 경로가 ask와 deny 양쪽에 있는 경우도 보지 않는다.
- 제안: 반대 방향 검사를 더한다.

**R11. 보호 경로를 하위 에이전트로 고치는 길이 문서에 없다** (3절 11항)
- 정당한 흐름 가운데 막히는데 적히지 않은 것: `team-lead.md:26-27`의 스크래치 → 최종 경로 복사(`cp … scripts/harness_hook/…`가 protected-write로 막힘), `git checkout -- scripts/harness_hook/…`·`git restore`로 되돌리기(막힘, `test-harness-hook.py:1138`이 고정), 설치본 훅의 손 갱신.
- 시험·린트·설치기·`handoff.py`·`incidents.py`·`checkpoint-commit.sh`는 통과한다(코드 대조, 약 20개 전수).
- 제안: `release-review` 또는 `dispatch-implementer`에 "하네스 저장소에서 보호 경로를 소유하는 디스패치는 스크래치에서 작업하고, 최종 반영은 편집 도구와 승인으로 한다" 한 줄.

**R12. 쓰지 않는 SessionStart 근거 기록** (3절 3항)
- c813b39는 "SessionStart 표준 출력이 모델 맥락에 들어간다"를 문서 문장으로 찾지 못했다고 적었다. 지금 문서에 있다: "`UserPromptSubmit`, `UserPromptExpansion`, `SessionStart`, and `PostModelSwitch`: Claude Code adds plain-text stdout as context that Claude can see and act on."(curl 확인) — https://code.claude.com/docs/en/hooks . 커밋 메시지는 고칠 대상이 아니니 `claude-code-facts`에 한 줄을 더한다.

### 참고

- **K1. 훅의 거짓 차단 두 꼴을 이번 검토에서 봤다**(각 1회). ① 하위 에이전트가 Grep `glob`에 제외 패턴 `!{HANDOFF.md,INCIDENTS.md,…}`을 주자 guard가 "INCIDENTS.md는 PM 전용"으로 막았다(`docs_rules.py:60-61`이 이름 포함만 본다). ② 검토자가 `.claude/settings.json`을 읽기만 하는 인라인 파이썬을 돌리자 "지시 문서와 훅 코드는 셸이나 스크립트로 고칠 수 없습니다"로 막혔다. 둘 다 오탐을 사용자가 감수한 범위(4절)에 가깝지만, 읽기를 쓰기로 보는 문구는 혼란을 준다.
- **K2. 훅 출력 인코딩이 셋이다.** `common.py:115-120` `ask()`만 ASCII 이스케이프를 쓰고 이유를 "콘솔 코드 페이지"로 적는다. `say()`(`:109-112`)와 `block()`·selfcheck(`:124-127`)는 한글을 그대로 낸다. 문서에는 인코딩 제약 문장이 없다(hooks 세 구간, 하위 에이전트 확인). 이번 세션에서 한글 stderr는 깨지지 않고 왔다. 한쪽 근거가 다른 쪽에 적용되지 않으니, 실측해 `claude-code-facts`에 적거나 한 방식으로 맞춘다.
- **K3. 훅 명령이 POSIX 셸 문법이다**(`$CLAUDE_PROJECT_DIR`, `2>/dev/null || echo`). 문서: 훅의 `shell`은 기본이 bash이고 "or to `"powershell"` on Windows when Git Bash isn't installed"(hooks, 하위 에이전트 확인). Git Bash가 없는 Windows에서 훅 전부와 selfcheck 경고가 조용히 안 돌 수 있다. README의 요구 사항에 Git Bash를 적는다.
- **K4. "종류를 생략한 호출도 `Agent(general-purpose)`에 걸린다"는 문서가 뒷받침하지 않는다.** 문서는 생략하면 `general-purpose`로 넘어간다는 것까지만 적는다(sub-agents, error-reference, 하위 에이전트 확인). 실측(2.1.332) 주장으로 두고 버전이 바뀌면 다시 잰다. `Agent(subagent-name)` 문법 자체는 문서와 맞다("Use the format `Agent(subagent-name)`", curl 확인).
- **K5. 플러그인 README의 관리 환경 조건이 문서보다 좁다.** `plugins/open-items/README.md:73`은 "관리형 설정, Team/Enterprise 로그인"만 적고, 문서(mods/admin)는 `managed-mcp.json`도 든다.
- **K6. `enabledPlugins` 검사의 이름 비교**(`modes.py:363`): `@` 앞 이름만 비교해 다른 마켓플레이스의 같은 이름이 켜져 있어도 켜짐으로 본다. managed·`--settings`는 읽지 않는다. 순서(local > project > user)는 문서와 맞다.
- **K7. `Bash(git push --force:*)` deny의 범위**: `git push origin main --force`, `--force-with-lease`, `git -C . push --force`는 deny에 안 걸리고 ask로 승인 창이 뜬다. 문서도 "a deny or ask rule covers the invocation Claude usually produces and isn't a security boundary"라고 적는다(permissions, 하위 에이전트 확인).
- **K8. `.claude/settings.local.json`과 `scripts/handoff.py`·`incidents.py`·`lint-harness.py`는 보호 목록 밖이다.** 앞의 둘은 세션 시작 훅이 직접 실행한다(`modes.py:397-422`). "스크립트 파일을 써서 실행"과 같은 종류의 알려진 우회다.
- **K9. 시크릿 훅의 비례성**: `secret_patterns.py`·`secret_rules.py` 559줄과 시험 393건. 37ef32c의 측정은 오탐률(정밀도)이지 필요성(실제 유출 건수)이 아니다. 정책은 사용자 결정이라 판정하지 않는다. 요청서 표현을 "오탐률 측정"으로만 적는 것을 권한다.
- **K10. 시험 시간 수치가 커밋마다 다르다**: a52fba2 "약 8분", 0904c4c "직렬 262초, -j 4 103~109초", 9dd4f12 "직렬 393초, -j 4 169초". 건수가 늘어 그럴 수 있으나 측정 조건이 적혀 있지 않다.
- **K11. 설치본에서 가리킬 수 없는 근거**: `release-review/SKILL.md:60·61·65`, `claude-code-facts/SKILL.md:51·69`가 하네스 저장소의 커밋을 가리키는데 설치기는 스킬 15개를 모두 프로젝트에 복사한다. `release-review:96`의 `DESIGN_NOTES.md`(59625d9가 밝힘)와 같은 꼴이다.
- **K12. 그 밖의 작은 어긋남**: README의 guard 행에 `incidents-direct`·하위 에이전트의 `HANDOFF.md` 읽기 차단이 빠짐(`README.md:281`), README "복사되지 않는 것"이 전부가 아님(`:54-55`), 3회 실패의 단위가 "같은 결함"(`tester-round/SKILL.md:28`)과 "같은 기능"(`CLAUDE.md`)으로 다름, Tier 2 전달 경로가 "team-lead 입력"(`tester-round/SKILL.md:14`)과 "PM이 직접"(`:16`)으로 다름, `dispatch-implementer/SKILL.md:185-188`이 프로젝트 태그 규칙을 하네스 전용 `release-review`로 보냄, `release-review:21`(block-report → "정의에 지시 한 줄")과 `incidents/SKILL.md:36`(장치 순서)의 처방 순서가 다름.

## 3. 3절 1~13항 판정

| 항 | 판정 | 대조 수·방식 | 한 줄 |
|---|---|---|---|
| 1 옮기다 사라진 규칙 | 수정 필요 | 약 200문장, 전수 | 하드 상한·재시도 범위·재시작 문장(R3). 의도적 제거는 커밋 메시지와 맞음 |
| 2 권한 규칙의 뜻 | 수정 필요 | 권한 규칙 30개 전수 | 경로 규칙의 뜻은 문서와 맞음. 백그라운드 거부 문장(R2), PowerShell 공백(R4) |
| 3 훅 등록과 입출력 | 이상 없음(참고 있음) | 등록 6개 전수, 입출력 지점 표본 | 이벤트·matcher·입력 필드·exit 2·SessionStart stdout 모두 문서와 맞음. K2·K3, R12 |
| 4 하위 에이전트 정의와 `Agent(...)` | 이상 없음(참고 있음) | 정의 9개 전수 | 프런트매터 필드는 모두 문서에 있음. 생략 호출 차단은 실측 주장뿐(K4) |
| 5 플러그인 `open-items` | 이상 없음(참고 있음) | 매니페스트·hooks.json·사용 API 전수 | 구조·API는 문서와 맞음. "초기 공개"만 낡음(R1). K5·K6 |
| 6 README와 실제 | 수정 필요(가벼움) | 약 90건, 전수 | 표·개수·설치 목록 일치. guard 행 누락, `clear` 설명(K12), 린트 P2 |
| 7 `claude-code-facts` 대 문서 | 수정 필요 | 34/45, 표본 | R1 |
| 8 문서 간 모순·낡은 사실 | 수정 필요 | 문서 29개 전수 | P1, R8, R9, K11, K12 |
| 9 기록 파일의 역할 | 수정 필요 | 기록 종류 5개 | SPEC 상태 칸(R5), 대기열 정의(R7). 결정의 상태(기본값/확정)와 출처는 이제 어디에도 남지 않음(참고) |
| 10 보호 목록의 일치 | 이상 없음(린트 한쪽 방향) | 9 대 9, 줄 단위 전수 | R10 |
| 11 훅 코드 보호의 대가 | 수정 필요 | 명령 약 20개 전수 | 비용은 README에 있음. 백그라운드는 실제보다 크게 적힘(R2), 하위 에이전트로 고치는 길이 없음(R11) |
| 12 필요성 축 | 근거 충분 13 / 약함 2(D·H 비례성) / 없음 0 | 16주제 전수 | 메시지만 보면 약한 주제가 많으나 CHANGELOG까지 보면 충분. 요청서의 출처 문장은 틀림(R6). N은 충분 |
| 13 알려진 한계의 처리 | 아래 | 4절 13행 전수 | — |

**12항 주제별** (근거 판정 / 겹침 / 담은 곳): A 충분 / 없음 / 맞음 · B 충분 · C 충분(INCIDENTS 직접 읽기 금지가 훅·스킬 셋에 반복, 하위 에이전트 사전 안내라 허용) · D 약함(메시지 기준, CHANGELOG로 보충) · E 충분(쪽지 읽기 절차가 네 곳에 — `pm-session:28` 축약 권장) · F 충분 · G1 충분(CHANGELOG 기준, 요청서 칸의 "사용자 지시 2026-11-20~21과 r1 지적"은 메시지에 없음) · G2 충분(`hook-messages.md`와 `dispatch-implementer:15`가 거의 같은 글자 — 허용) · H 정책 판정 밖, 비례성 약함(K9) · I 충분 · J 충분(CHANGELOG 기준) · K 충분 · L 충분 · M 충분(CHANGELOG 기준) · N 충분(R6) · O 충분.

G2 문구 파일의 장애 처리는 적절하다: `common.py:42-52`는 파일·절이 없거나 빈칸이 틀리면 기본 문구를 내고 판정은 바꾸지 않는다. 다만 린트가 빈칸 이름({rel} 등)이 코드가 넘기는 키와 맞는지는 보지 않는다(미확정: 시험 묶음 `messages`가 잡는지 확인하지 못함).

**13항 — 4절 한계의 처리**
- 푸시 전에 고칠 것: 없음. 푸시 전 수정은 P1·P2다.
- 태그(실운행 시험) 전에 잴 것: ① ask 승인 창과 승인 뒤 반영을 대화형에서(4e67dd5 등), ② 백그라운드 하위 에이전트의 승인 창이 주 세션에 뜨는지(R2. 문서는 뜬다고 적는다), ③ `HANDOFF.md`의 빈 파일·줄머리 둘뿐인 쪽지가 `clear`로 지워지는 것(44a18c0, 8927d9f) — 사용자 내용이 지워지는 유일한 한계라 이것만 고치기를 권한다.
- 두어도 되는 것: PowerShell 읽기 목록의 좁음, 훅이 알아보지 못하는 우회, 사용자가 감수한 오탐, 설치본 미추종(README:115-117에 안내 있음), `open-items` 화면 미확인, 린트의 뜻 검사 한계, 시험 러너의 `-j` 시험 부재, 검증 자료의 표본 크기.

## 4. 요청서에 대한 정정

- 1절 "근거는 커밋 메시지의 '왜'에 적힌 것만 옮겼다" — 40/74 커밋에 "왜" 줄이 없다(R6).
- 2절 "HEAD `9dd4f12`" — 요청서 커밋 뒤의 HEAD는 `8243247`이다(차이는 요청서 파일 하나).
- 3절 2·11항 "승인 창이 없는 실행(`-p`, 백그라운드 하위 에이전트)" — 백그라운드 하위 에이전트는 문서상 주 세션에 승인 창이 뜬다(R2).
- 5절 플러그인 시험 "명령의 인자는 … 저장소 문서에서도 못 찾음" — 공식 문서와 지운 `doc-gate` README에 있다(1절). `plugins/open-items/README.md`에 한 줄 넣기를 권한다.
- 4절 "`claude-code-facts` 71행의 실측 예시는 `CODING_GUIDE.md`로 남아 있다" — 맞다(R1).

## 5. prompt-audit (`/doctor prompt-audit`)

### 전제

- **범위**: 저장소 루트(`D:/BorryBox/borry/agentview/borry-claude-harness`)의 지시 문서 — `CLAUDE.md`, 스킬 15개(`.claude/skills/*/SKILL.md`), 에이전트 정의 9개(`.claude/agents/*.md`), 훅이 모델에게 내보내는 `.claude/hook-messages.md`. 합계 2,049줄. README·DESIGN_NOTES는 사람용 문서라 범위 밖. 플러그인 도구 설명(`plugins/open-items/hooks/register.tsx`의 `$.tool.register` description)은 읽지 않았다(3그룹 미감사).
- **대상 모델**: 요청이 모델을 정하지 않았으므로 이 감사를 돌린 모델 Claude Opus 5.5. `CLAUDE.md`는 PM 세션 모델로 fable을 먼저 들므로 Claude Fable 5.2에도 걸린다. 모델을 고정한 정의는 그 모델: `sonnet` → Claude Sonnet 5.5(agent-builder, spec-writer, tester), `haiku` → Claude Haiku 5.5(doc-writer), `opus` → Claude Opus 5.5, `fable` → Claude Fable 5.2(incidents-summarizer).
- **git 이력**: 감사 규칙상 git 2.45 이상이 필요한데 이 기기는 `git version 2.38.0.windows.1`이라 이 절의 감사는 git blame·log를 쓰지 않았다(1~4절의 검토는 git을 썼다). 그래서 모순 지적의 "어느 쪽이 새로운가"는 이 절에서 판단하지 않는다.
- 심볼릭 링크는 없었다. .env files, credential files, private keys, and a coding agent's settings and MCP files are outside this audit, so a prompt or model ID kept in one may not have been checked.
- 이 감사는 코드나 프롬프트를 돌리지 않았으므로 어떤 변경도 프로젝트에서 효과를 재지 않았다. 각 변경은 믿기 전에 시험한다.

### 요약

가장 영향이 큰 것은 2그룹(설정 파일)이다. ① `handoff-writing`이 체크포인트 스크립트로 커밋하라는 줄이 커밋 승인 게이트와 맞선다(P1과 같음). ② `claude-code-facts`가 저장소 코드·현재 문서와 맞지 않는 사실을 사실로 적는다. ③ 스킬 곳곳에 "이전엔 …였으나", "이제 강제됨", "(… 반영 완료)" 같은 경위 서술이 남아 있는데, 이 저장소의 `CLAUDE.md`는 스스로 "이력과 경위는 커밋 메시지에 둔다"고 정한다. 1그룹의 압박 표현(대문자 MUST/NEVER, "반드시" 남발)은 거의 없고, 있는 것은 이유를 달고 있다(`team-lead.md:50`의 NEVER는 이유가 붙어 있어 지적하지 않음).

그룹별 건수: 1그룹 2(모두 flag) · 2그룹 11 · 3그룹 미감사 · 4그룹 해당 없음(요청을 만드는 코드가 없다. 에이전트 명단에는 같은 일을 하는 정의가 없다).

### 지적 (확신 높은 것부터)

| # | 위치 | 원문 | 패턴 | 왜 맞지 않나 | 확신 | 조치 |
|---|---|---|---|---|---|---|
| A1 | `.claude/skills/claude-code-facts/SKILL.md:74` | "…HANDOFF.md·옛 RUN_LOG.md·INCIDENTS.md의 내용을 보는 명령만 판정한다. … `Set-Content`·`Out-File` 같은 쓰기 cmdlet, `[IO.File]::`은 판정하지 못한다" | 2그룹 Volatile specifics | 저장소 코드가 반박한다: `docs_rules.py:239` `powershell_verdict`, `shell.py:568` `parse_powershell` | 높음 | rewrite (diff 1) |
| A2 | `.claude/skills/claude-code-facts/SKILL.md:71` | "`echo 시험 >> CODING_GUIDE.md`는…" | 2그룹 Volatile specifics | `CODING_GUIDE.md`는 저장소에 없다 | 높음 | rewrite (diff 2) |
| A3 | `.claude/skills/claude-code-facts/SKILL.md:56` | "문서는 이 API를 초기 공개라고 적는다." | 2그룹 Volatile specifics | 현재 문서: "Mods are on by default"(curl 확인) | 높음 | rewrite (diff 3) |
| A4 | `.claude/skills/release-review/SKILL.md:78` | "(PM 레벨 하드 상한과 같은 논리 — 서브 에이전트와 달리 PM은 사용자에게 물을 수 있다)" | 2그룹 Volatile specifics | 가리키는 규칙이 저장소 어디에도 없다(R3) | 높음 | rewrite (diff 4) |
| A5 | `.claude/skills/handoff-writing/SKILL.md:48` | "승인 창이 뜨지 않는 실행(`-p`·백그라운드)에서는 편집이 거부되니" | 2그룹 Volatile specifics | 현재 문서가 반박한다: 백그라운드 하위 에이전트의 승인 창은 주 세션에 뜬다(curl 확인) | 높음 | rewrite (diff 5) |
| A6 | `.claude/agents/doc-writer.md:3` | "specs, decision logs, task write-ups, agent handoff notes" | 2그룹 Volatile specifics (description) | 결정 기록 문서는 없고, 쪽지는 PM만 쓰며 하위 에이전트는 읽지도 못한다. specs는 spec-writer 소유 | 높음 | rewrite (diff 6) |
| A7 | `.claude/skills/handoff-writing/SKILL.md:46` 대 `scripts/checkpoint-commit.sh:2-5`·`README.md:264` | "`scripts/checkpoint-commit.sh`로 커밋한다." | 2그룹 Contradiction / Blanket approval requirements | 같은 점(PM의 의미 있는 커밋)을 반대로 말한다 | 높음 | flag — 바뀌는 쪽이 승인 게이트라 사용자가 정한다(P1) |
| A8 | `.claude/skills/tester-round/SKILL.md:16` | "이전 구현은 "team-lead가 tester를 포그라운드로 호출한다"였으나, 스모크 운행(2026-10-08)에서 …" | 1d Migration-relative phrasing, 2그룹 History narratives | 지금 규칙은 "호출자는 PM"이다. 옛 규칙은 모델이 본 적 없는 대안을 만든다. 이 저장소 `CLAUDE.md`도 "이력과 경위는 커밋 메시지에 둔다" | 중간 | rewrite (diff 7) |
| A9 | `.claude/skills/dispatch-implementer/SKILL.md:138`, `:143`, `:164`, `:174` | "(이전엔 스텁 파일명을 따로 바꾸라고 했지만, …)", "(`team-lead.md` 반영 완료)", "— 이제 기술적으로 강제됨", "(2026-10-16 한정 추가)" | 1d Migration-relative phrasing | 위와 같다 | 중간 | rewrite (diff 8) |
| A10 | `.claude/skills/dispatch-implementer/SKILL.md:71` | "시크릿 파일 열람 금지. 가능하면 `settings.json`의 `deny`로도 막는다 — **산문은 강제가 아니다.**" | 2그룹 Volatile specifics | 시크릿 파일 읽기·쓰기는 이제 훅이 막는다(`scripts/harness_hook/secret_rules.py`, 37ef32c) | 중간 | flag — 금지 문장이라 줄이는 쪽은 사용자가 정한다 |
| A11 | `.claude/skills/project-docs/SKILL.md:32` | "`CLAUDE.md`, `HANDOFF.md` \| PM \| 하네스 루트에만, 딱 1개씩만 존재" | 2그룹 Contradiction | `scripts/install-into-project.sh:12`는 두 파일을 프로젝트 루트에 둔다 | 중간 | flag — 하네스 폴더 모델과 설치 모델 중 어느 쪽을 적을지 사용자가 정한다 |
| A12 | `.claude/skills/dispatch-implementer/SKILL.md:108-111`, `:206`, `CLAUDE.md` "검증" 절 | "두 운행 합계 6/6" 두 번, "지금까지의 반박은 전부 에이전트가 옳았다" | 1c Padding (반복) | 세 곳이 같은 말을 한다. 서로 맞으므로 keep-list 8에 해당 | 낮음 | flag |
| A13 | `CLAUDE.md` "PM이 하지 않는 일" | "프로젝트 소스 코드를 직접 쓰거나 고치지 않는다." | 1d Standing delegation mandates | 대상 모델 Opus 5.5는 스스로 위임을 많이 하는 쪽이라 위임 강제는 비용을 키울 수 있다. 그러나 이 줄은 사용자가 세운 역할 분리이고, 같은 꼴의 사고(#5)가 2회 열려 있어 실패가 재현된다. 같은 파일에 "얕은 구조 파악은 직접"이라는 언제-위임하지-않을지 규칙도 있다 | 낮음 | flag — 바꾸지 않기를 권한다 |
| A14 | `.claude/skills/pm-session/SKILL.md:10`, `:20`, `:37`, `:39-40`, `.claude/skills/tester-round/SKILL.md:12`, `.claude/skills/plan-review/SKILL.md:13-15`, `.claude/skills/pre-push-check/SKILL.md:22-26` | "PJT4에서 …", "PJT5에서 …", "PJT06에서 …" | 2그룹 History narratives | 규칙의 이유로 쓰인 사례라 keep-list 1(이유는 맥락)에 걸친다. 매 세션이 아니라 스킬을 부를 때만 읽힌다 | 낮음 | flag — 이유 한 줄만 남기고 사례는 커밋 메시지로 옮길지 사용자가 정한다 |
| A15 | `.claude/agents/agent-builder.md:31` | "model: <haiku \| sonnet \| opus — pick the cheapest model that can do the job>" | 2그룹 Contradiction (약함) | `CLAUDE.md` 모델 표는 incidents-summarizer에 fable을 쓴다. 템플릿에 fable이 없다 | 낮음 | flag |

부스터를 지운 항목은 없다. 따라서 "추론이 얕아지면 effort를 올리라"는 안내는 해당하지 않는다.

### 제안 diff (확신 높음·중간, rewrite만 — 적용하지 않음)

**diff 1** — `.claude/skills/claude-code-facts/SKILL.md:74`
```diff
-- **Windows에 Git Bash가 있으면 `Bash`에 `deny` 규칙이 하나라도 있을 때 PowerShell 도구가 경고 없이 꺼진다. `CLAUDE_CODE_USE_POWERSHELL_TOOL=1`을 주면 켜진다**(공식 tools-reference, 실측 2.1.332: 하네스 설치본에서 기본으로는 없었고 이 변수를 주자 켜졌다). 하네스의 `deny`에는 `Bash(git push --force:*)`가 있다. `guard`·`tool-failure` 훅은 PowerShell 도구에도 연결돼 있다(HANDOFF.md·옛 RUN_LOG.md·INCIDENTS.md의 내용을 보는 명령만 판정한다. 파서가 셸(POSIX)용이라 `-Path` 같은 이름 붙은 인자, `Set-Content`·`Out-File` 같은 쓰기 cmdlet, `[IO.File]::`은 판정하지 못한다).
+- **Windows에 Git Bash가 있으면 `Bash`에 `deny` 규칙이 하나라도 있을 때 PowerShell 도구가 경고 없이 꺼진다. `CLAUDE_CODE_USE_POWERSHELL_TOOL=1`이나 범위를 정한 `PowerShell(...)` 규칙이 있으면 켜진다**(공식 tools-reference, 2026-12-06 확인. 실측 2.1.332: 하네스 설치본에서 기본으로는 없었고 이 변수를 주자 켜졌다). 하네스의 `deny`에는 `Bash(git push --force:*)`가 있다. **`Bash` 권한 규칙은 PowerShell 도구를 막지 않는다**("a `Bash` rule doesn't restrict the PowerShell tool") — PowerShell 도구를 켜면 git 승인 규칙과 강제 푸시 거부가 그쪽에는 없다. `guard`·`tool-failure` 훅은 PowerShell 도구에도 연결돼 있다: 지시 문서·훅 코드의 이름이 든 명령은 읽기 목록에 있는 것만 통과시키고(`docs_rules.py` `powershell_verdict`), 시크릿 규칙은 `Set-Content`·`Add-Content`·`Out-File`을 안다.
```

**diff 2** — `.claude/skills/claude-code-facts/SKILL.md:71`
```diff
-… `echo 시험 >> CODING_GUIDE.md`는 `ask` 규칙을 그냥 지나가 파일이 바뀌었고, …
+… 당시 지시 문서였던 파일에 `echo 시험 >>`로 쓰자 `ask` 규칙을 그냥 지나가 파일이 바뀌었고, …
```

**diff 3** — `.claude/skills/claude-code-facts/SKILL.md:56`
```diff
-… 조직이 Claude Code를 관리하는 환경에서는 사용자가 설치한 플러그인의 `classic.*` 훅이 돌지 않는다. 문서는 이 API를 초기 공개라고 적는다.
+… 조직이 Claude Code를 관리하는 환경(관리형 설정이나 `managed-mcp.json`이 있는 기기, Team·Enterprise `/login`)에서는 사용자가 설치한 플러그인의 `classic.*` 훅이 돌지 않는다. 모드는 v2.1.287부터 기본으로 켜진다(공식 mods/overview, 2026-12-06 확인).
```

**diff 4** — `.claude/skills/release-review/SKILL.md:78-79`
```diff
-  - 상한에 닿았는데 이견이 남으면 **사용자가 결정한다**(PM 레벨 하드 상한과 같은 논리 — 서브
-    에이전트와 달리 PM은 사용자에게 물을 수 있다).
+  - 상한에 닿았는데 이견이 남으면 **사용자가 결정한다**(서브 에이전트와 달리 PM은 사용자에게
+    물을 수 있다).
```
(R3의 ①에서 `CLAUDE.md`에 상한 규칙을 되살리기로 하면 이 hunk는 필요 없다.)

**diff 5** — `.claude/skills/handoff-writing/SKILL.md:48`
```diff
-- 셸이나 스크립트로 본문을 쓰지 않는다(훅이 막는다). 승인 창이 뜨지 않는 실행(`-p`·백그라운드)에서는 편집이 거부되니, 쪽지 전문을 답으로 보이고 사용자가 붙여 넣는다.
+- 셸이나 스크립트로 본문을 쓰지 않는다(훅이 막는다). 승인 창이 뜨지 않는 실행(`-p`)에서는 편집이 거부되니, 쪽지 전문을 답으로 보이고 사용자가 붙여 넣는다.
```

**diff 6** — `.claude/agents/doc-writer.md:3`
```diff
-description: Writes and formats project documentation — specs, decision logs, task write-ups, agent handoff notes — in Markdown, from information already gathered by the caller. …
+description: Writes and formats user-facing project documentation — READMEs, usage guides, task write-ups — in Markdown, from information already gathered by the caller. Does not write SPEC/TECH_SPEC (their writers own them) or HANDOFF.md (the PM writes it). …
```
(`CLAUDE.md` 호출 구조의 "doc-writer(사용자용 문서)"와 맞춘 것이다. 뒤의 "Use whenever … / Does NOT explore …"는 그대로 둔다.)

**diff 7** — `.claude/skills/tester-round/SKILL.md:16`
```diff
-- **호출자는 PM이다**(2026-10-08 변경). team-lead는 통합만 하고 기능 그룹·실행 방법을 보고하고, PM이 그룹별로 tester를 호출해 판정을 받아 team-lead에 전달한다. 이전 구현은 "team-lead가 tester를 포그라운드로 호출한다"였으나, **스모크 운행(2026-10-08)에서 `run_in_background: false`를 넣어도 비동기로 전환됨이 확인됐다** — 그 뒤 team-lead가 완료 알림으로 판정을 마칠 수도 있고(2026-10-08), 빈 채로 반환할 수도 있다(PJT4). 믿을 수 없는 전제라 PM으로 올렸고, PM 포그라운드 호출은 같은 턴에 보고가 돌아오는 것이 확인됐다 — 단 **이 확인은 fork mode가 꺼진 세션 한정이다**(2026-10-16 한정 추가, `claude-code-facts` 스킬의 fork mode 항목 참고). PM은 호출마다 `model`과 tier를 직접 넘긴다.
+- **호출자는 PM이다.** team-lead는 통합만 하고 기능 그룹·실행 방법을 보고하고, PM이 그룹별로 tester를 호출해 판정을 받아 team-lead에 전달한다. 하위 에이전트가 띄운 tester는 기다릴 수 없기 때문이다([claude-code-facts 스킬 "에이전트 호출"](../claude-code-facts/SKILL.md#에이전트-호출)). PM은 호출마다 `model`과 tier를 직접 넘긴다.
```

**diff 8** — `.claude/skills/dispatch-implementer/SKILL.md`
```diff
-  위험이 없다 (이전엔 스텁 파일명을 따로 바꾸라고 했지만, 스크래치 격리가 이를 대체한다).
+  위험이 없다.
@@
-  (남의 스텁이었을 뿐이므로) 조용히 버린다 — 문제로 보고하지 않는다. 다만 소유자가 불분명하거나
-  겹치는 경우는 team-lead가 임의로 고르지 않고 PM에게 보고한다 (`team-lead.md` 반영 완료).
+  (남의 스텁이었을 뿐이므로) 조용히 버린다 — 문제로 보고하지 않는다. 다만 소유자가 불분명하거나
+  겹치는 경우는 team-lead가 임의로 고르지 않고 PM에게 보고한다.
@@
-- **버전 관리(git)로 롤백 지점 확보 — 이제 기술적으로 강제됨**: 이 하네스는 그 자체로 git
+- **버전 관리(git)로 롤백 지점 확보 — 권한 규칙이 강제한다**: 이 하네스는 그 자체로 git
@@
-  **단 이 "승인 없이 자동 실행"은 workspace trust를 수락한 뒤에만 성립한다**(2026-10-16 한정 추가) —
+  **단 이 "승인 없이 자동 실행"은 workspace trust를 수락한 뒤에만 성립한다** —
```

바뀌는 문구("하드 상한", "이전엔 스텁", "반영 완료", "초기 공개", "·백그라운드)")를 `scripts/*.py`에서 찾았으나 단언하는 시험·린트는 없었다.
