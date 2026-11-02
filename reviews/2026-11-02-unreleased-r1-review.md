# 릴리스 교차검증 r1-review — `[Unreleased]` 2026-11-02 PJT06 운행 교훈 (v0.2.3 후보)

**작성**: 2026-11-02, 검토자 측 PM 세션(사용자가 이 하네스 폴더에서 직접 연 새 세션 — ⓐ 방식, 모델 fable, Claude Code 2.1.316). 변경을 만든 쪽이 아니다.
**선행**: `reviews/2026-11-02-unreleased-r0-request.md`(요청서, 4문서 바깥). **이 문서가 4문서 중 1번째**다.
**상태**: 제안이며 **아무것도 반영하지 않았다.** 이 파일 하나만 생성했다(검토 뒤 `git status`: 변경 15건은 검토 시작 전 16:00 스냅샷의 sha256과 동일, 추가는 이 파일만). 다음은 작성자 측의 r2-response.
**기준**: `ORCHESTRATION.md` "릴리스 교차검증 상한"과 "알려진 한계"의 공식 문서 인용 검증 방법 5줄. 요청서 §5의 보고 형식(`[등급] 파일:절 — 문제 — 근거 — 제안`)을 따른다.

**이 문서는 필수 읽기가 아니다.** 확정 결과는 `CHANGELOG.md`·`RUN_LOG.md`가 소유한다.

---

## 0. 범위와 방법

| | 값 |
|---|---|
| 검토 대상 | 작업트리 미커밋 `git diff` 전량(14파일 +101/−18) + 신규 `.claude/skills/smoke-round/SKILL.md`(41행). 요청서 §1의 #1~#12 전부 |
| 대상 아님 | `9c23ba4` 이하. 단 **이번 묶음이 "릴리스 묶음으로서 자기 정합"인지**(요청서 §0·F)를 보라고 했으므로, 릴리스 커밋에 함께 실리는 서술 중 이번 묶음이 전제로 삼거나 HANDOFF가 "이번 교차검증에서 다룬다"고 적어 둔 것은 봤다(§2-F3·F4). 그 외는 다시 열지 않았다 |
| 공식 문서 (두 수단) | ① `curl -sL https://code.claude.com/docs/en/<page>.md` 원문 9종을 스크래치에 저장해 전문 `grep`(절단 없음): sub-agents 116,225B(1,472행) / skills 118,879B / cli-reference 51,769B / settings 44,779B / permissions 90,325B / hooks 284,268B / memory 55,180B / best-practices 52,170B / env-vars 187,070B. ② `WebFetch`(요약기 경유): sub-agents 0~100,000 + 100,000~116,219(전량), skills 0~100,000 + 100,000~118,821(전량), cli-reference 전량, best-practices 전량. **"없음" 판정은 전부 ①의 전문 grep으로 확정**했고, 아포스트로피(`'`/`’`)·마크다운 링크 괄호가 끼는 문장은 그 글자를 빼고 다시 찾았다(방법론 ①·②·③) |
| 저장소 증거 | `git ls-files --eol`(색인 LF / 작업트리 CRLF), 작업트리 15파일 CRLF 바이트 검사(전부 CRLF, 홀로 LF 0, 끝 개행 있음), PJT06 `embepjt/RUN_LOG.md`·`DECISIONS.md`의 해당 항목(행 번호 아래), 하네스 `RUN_LOG.md` 2026-11-02 항목 |
| 재현 | 체크포인트 스크립트를 스크래치의 빈 저장소에 복사해 `sh`로 3회 실행(§2-B) |
| 세션 관측 | 이 세션의 Agent 도구에는 `run_in_background` 파라미터가 **없고**, 네이티브 `subagent_type` 목록에 `tester`만 없다(agent-builder·doc-writer·spec-writer·team-lead·tech-spec-writer는 있음). HANDOFF의 두 주의 사항과 일치. 문서가 아니라 관측이므로 따로 표시한다 |

---

## 1. 공식과 일치하는 것 (확인 사항 — 반박 대상 아님)

| 항목 | 공식 근거 | 비고 |
|---|---|---|
| 반복 절차·체크리스트는 스킬에 둔다(#9의 전제) | skills 11행: "Create a skill when you keep pasting the same instructions, checklist, or multi-step procedure into chat, or when a section of CLAUDE.md has grown into a procedure rather than a fact." / best-practices 187행 절 제목 "Put team procedures in skills" | `smoke-round` SKILL.md·ORCHESTRATION 종료 체크리스트 3번·DECISIONS 절차-D5의 "공식 문서는 … 스킬에 두라 한다"는 **원문 그대로의 근거가 있다** |
| `.claude/rules/`는 스킬의 대안이 아니다(요청서 A ①) | memory 166~176행: `.claude/rules/`는 "instructions … organized into multiple files", `paths:`로 파일 경로에 스코프. best-practices 176행: "If a rule only matters in one part of the codebase, put it in `.claude/rules/` with a `paths:` filter" | rules는 **항상 또는 경로 조건으로 로드되는 지시**, 스킬은 **호출될 때만 본문이 로드되는 절차**. 스모크 라운드는 절차이므로 스킬이 맞다 |
| 스킬 프런트매터 규격(#9) | skills 391행 "All fields are optional. Only `description` is recommended … Claude Code ignores a field it doesn't recognize without reporting an error." 397~399행 `name`(디렉터리명 기본), `description`("Put the key use case first: the combined `description` and `when_to_use` text is truncated at 1,536 characters"). 553행 "Keep `SKILL.md` under 500 lines." | 7종 전부 `name`·`description`만 쓴다. description 길이(코드포인트): smoke-round **143**, 나머지 79~167 — 요청서 수치와 일치, 상한 1,536의 1/10. 본문 41행 |
| 스크래치·작업 파일 위치는 공식이 정하지 않는다(요청서 A ③) | skills 118,879B 전문 grep `scratch` **0건**; memory·best-practices도 0건(best-practices 162행 "from scratch"는 관용구). WebFetch 양쪽 절반 모두 "no mention" | 작성자 판단("공식은 스크래치 위치를 정하지 않는다") **맞다**. 충돌 없음 |
| `allow`는 "승인 없이 실행"일 뿐 결과를 정하지 않는다(요청서 B ①) | cli-reference 67행 `--allowedTools`: "Tools that execute without prompting for permission"; permissions 766행 allow 규칙은 "grant capability" | exit 2로 멈추는 것과 allow의 의미는 직교한다. 충돌 없음 |
| 프로젝트 `allow`는 trust 전·`-p`에서 쓰이지 않는다(#10 ⓑ "`--allowedTools` 명시") | permissions 793~798행 표: `claude -p` 열 — "`permissions.allow` rules … Not used. Claude Code prints a `this workspace has not been trusted` warning to stderr" | ⓑ 조건의 근거가 공식 그대로다 |
| `CLAUDECODE` 환경변수 | env-vars 187행: "Set to `1` in subprocesses Claude Code spawns (Bash and PowerShell tools, …). Use to detect when a script is running inside a subprocess spawned by Claude Code." | 지우는 이유(중첩 실행 감지 회피)와 맞는다. **`CLAUDE_CODE_ENTRYPOINT`는 env-vars 187,070B 전문 grep 0건** — 문서 밖 변수다(§2-E 정보) |
| 백그라운드 서브에이전트 도구 목록·`SendMessage` 재개 | sub-agents 1118~1146행 "Resume subagents" 절 | #6의 검토 근거(§2-C) |
| 서브에이전트 compaction과 transcript | sub-agents 1158행: "**Main conversation compaction**: when the main conversation compacts, subagent transcripts are unaffected. They're stored in separate files." | #6 판정의 핵심 근거(§2-C) |

---

## 2. 요청서 A~F 답변

### A. 스킬 `smoke-round`의 규격과 자리 (#9) — **이상 없음**, 확인 권장 1건

- **[정보]** `.claude/skills/smoke-round/SKILL.md` 프런트매터 — ① 스킬이 맞다(§1 첫 두 행) ② description은 "언제"(tester 라운드 종료·SW 기준 전부 PASS·남은 기준을 사용자에게 넘길 때)와 "무엇"(수동 스모크 라운드 절차)을 앞에 둬 공식 "Put the key use case first"에 맞는다 ③ `.scratch/` 규칙은 공식과 충돌하지 않는다(전문 0건). **이상 없음.**
- **[확인 권장]** `smoke-round` §1 — 작업 파일 `.scratch/smoke-<날짜>.md`를 쓰라면서 `.scratch/`가 그 프로젝트 `.gitignore`에 있는지 확인하는 줄이 없다. 하네스 `.gitignore`에는 있지만 `install-into-project.sh`는 `.gitignore`를 복사하지 않는다(84~86행은 스킬만 복사). PJT06은 직접 넣었다(`embepjt/.gitignore` 5행). — 근거: 저장소 확인 — 제안: §1 첫 항목에 "`.scratch/`가 `.gitignore`에 있는지 먼저 확인(`git check-ignore -v .scratch/`)" 한 줄. `pre-push-check` 6번이 원격 트리의 `^\.scratch/`를 잡지만 그건 푸시 직전이다.
- **[정보]** CHANGELOG 11-02 절의 "spec-kit·BMAD도 템플릿은 프레임워크가, 생성물은 고정 위치에 둔다"는 공식 Claude Code 문서 밖의 주장이라 이 검토에서 확인하지 않았다. 근거 문장이 아니라 비유이므로 그대로 둬도 된다.

### B. 체크포인트 스크립트 가드 (#2) — **이상 없음**(①·②), ③은 측정 결과로 답한다

- **[정보]** `scripts/checkpoint-commit.sh` 14~20행 — **재현**: 작업트리 파일(CRLF 그대로)을 스크래치의 `git init` 직후 저장소에 복사하고 미추적 파일 1개를 둔 뒤 `sh scripts/checkpoint-commit.sh t1` → stderr "checkpoint 생략: 첫 커밋이 없는 저장소 …", **exit 2, 스테이징 0, 커밋 0**. 첫 커밋을 만든 뒤 같은 명령 → exit 0, `checkpoint: t2` 커밋 생성. `bash`로도 exit 0. 작성자의 실측(요청서 B ③)을 **다른 세션·다른 저장소에서 재현**했다.
- **[정보]** `allow` 규칙과의 충돌 없음(§1), team-lead 8단계의 "Skip it, and say so in your report"와 스크립트의 stderr 메시지가 짝을 이룬다. 단 두 조건의 범위가 다르다 — 스크립트는 `HEAD` 없음만 막고, "팀 소유 밖 미추적 파일"은 team-lead의 판단이다. 정의 문장이 "the script now refuses to run with no `HEAD`"라고 범위를 적고 있으므로 **서술은 정확**하다. 이상 없음.
- **[확인 권장]** 요청서 B ③ `.gitattributes` — 측정: `git ls-files --eol scripts/checkpoint-commit.sh` = **`i/lf w/crlf`**(`core.autocrlf=true`). 즉 **저장소 색인은 LF**이고 CRLF는 Windows 작업트리에만 있다. 리눅스·macOS에서 clone하면 LF로 나오므로 "다른 셸" 문제는 clone 경로에는 없다. 남는 경로는 `install-into-project.sh`가 Windows 작업트리의 CRLF 파일을 `cp`로 넘기는 설치본인데, 그것도 같은 Windows에서 Git Bash로 실행된다. — 제안: `.gitattributes`는 **이번 릴리스에 넣지 않아도 된다.** CHANGELOG "추가로 넘긴 것" 항목에 "색인은 LF(`git ls-files --eol`)라 clone 경로는 문제 없음, 설치본(cp) 경로만 남음" 한 구절을 붙여 다음 사람이 같은 측정을 반복하지 않게 한다.

### C. 압축 뒤 `SendMessage` 불가 서술 (#6) — **수정 필요 1건**

- **[수정 필요]** `ORCHESTRATION.md`:533 "압축을 쓸 때", `.claude/skills/dispatch-implementer/SKILL.md`:118~120, CHANGELOG 11-02 절 — "**압축 뒤에는 이전 서브에이전트를 `SendMessage`로 재개할 수 없다**(에이전트 ID가 사라진다)"는 공식과 방향이 다르다. 공식 sub-agents: 1158행 "when the main conversation compacts, subagent transcripts are unaffected"; 1154행 "You can also ask Claude for the agent ID … or find IDs in the transcript files at `~/.claude/projects/{project}/{sessionId}/subagents/`. Each transcript is stored as `agent-{agentId}.jsonl`."; 1168행 "Names Claude gave from the main conversation since its last compaction survive the restart. A name from before that compaction doesn't. To find the ID for a name, look for that name in the `agent-{agentId}.meta.json` files"; 1170행 "After one message by ID, the subagent's name works again". 즉 압축으로 사라지는 것은 **PM 컨텍스트 안의 ID·이름**이고, 에이전트 자체와 transcript는 남으며 **ID를 디스크에서 찾아 보내면 재개된다**고 적는다(이 절은 "after a restart" 제목 아래 있지만 기준은 "since its last compaction"이다). PJT06 실측(`embepjt/RUN_LOG.md` 53·84행 "세션 목록에서 사라져 재개 불가")은 "ListAgents에 안 보였다"는 관측이고, ID로 재개를 시도한 기록은 없다. — 제안: "재개할 수 없다"를 "**압축 뒤 PM 컨텍스트에서 에이전트 ID·이름이 사라진다(PJT06 2회 관측).** 공식은 ID가 `~/.claude/projects/{project}/{sessionId}/subagents/agent-*.meta.json`에 남고 ID로 보내면 재개된다고 적는다 — **미실측**. 그래서 재개가 필요하면 압축 전에 끝내고, 압축 뒤라면 ID를 찾아 보내거나(미실측) 새 에이전트에 확인된 사실을 브리핑한다"로. 결정(새 에이전트 브리핑)은 유지해도 되고, "불가"만 "미실측"으로 내린다. 세 곳(ORCHESTRATION·dispatch-implementer·CHANGELOG) 같은 문장으로.

### D. `pre-push-check` §1 명령 (#1) — **이상 없음**

- **[정보]** `.claude/skills/pre-push-check/SKILL.md`:12~27, 80~83 — `git ls-remote --heads --tags origin`은 원격에 질의만 하고 로컬 참조를 바꾸지 않는다. `git fetch --prune origin`은 **로컬** 추적 참조만 갱신·삭제하고 원격에는 쓰지 않는다. "`git branch -a`·`origin/<브랜치>`는 로컬 캐시된 추적 참조"는 git의 동작 그대로다(추적 참조는 fetch/push 때만 갱신). `.claude/settings.json`의 `ask`는 `git commit`·`tag`·`push`·`reset`·`rm`·`clean`뿐이라 두 명령은 게이트에 걸리지 않는다. PJT06 근거 `embepjt/RUN_LOG.md` 140~141행에 오보와 `ls-remote` 확인이 있다. §1이 `git remote -v`를 먼저 두어 "복사된 `.git`의 `origin`이 옛 저장소를 가리키는 경우"도 눈으로 걸러낸다. 공식 Claude Code 문서의 대상이 아니므로 git 의미론과 저장소 확인으로 답했다.
- **[정보]** 20행 "원격 `main`이 이미 팀원 머지로 앞서 있던 적이 있다"는 PJT5 사례 서술이라 `main`이 남아 있어도 된다. 명령에서 `main` 가정은 제거됐다(80행 `<기본 브랜치>`).

### E. ORCHESTRATION 줄 수와 중복 — **확인 권장 1건**, 나머지 작성자 의견 수용

- **[정보]** 613행(10-28 종결 608 → +5). "소규모 수정 경로"(574행)는 조건 3개 + 주체 + 범위 밖 처리 — **규칙**이다, 본문에 둔다는 작성자 의견에 동의. "병렬 호출과 최종 전체 실행"(268행)과 `tester.md` Process 0의 중복도 한쪽은 PM 규칙·한쪽은 tester 행동이라 의도대로 둔다.
- **[확인 권장]** `ORCHESTRATION.md`:139 "검토자 세션의 개설" — ⓐ/ⓑ의 **선택과 주체**는 규칙이지만, ⓑ 뒤의 조건 5개(프롬프트 저장, curl 도구, 문서 수정 금지, `--resume`, 환경변수 2개 삭제 + `--allowedTools`)와 실측 비용은 **절차**다. 같은 교차검증이 세 번(10-20·10-28·11-02) 같은 r0 골격·보고 형식·검토자 프롬프트를 반복했다 — skills 11행 "when you keep pasting the same instructions, checklist, or multi-step procedure"에 해당한다. — 제안: 이번 릴리스에서는 139행을 그대로 두고(새 논증을 늘리지 않음), **다음 릴리스 후보**로 `release-review` 스킬(r0 요청서 템플릿·r1 보고 형식·ⓑ 개설 절차·검토자 프롬프트 원문)을 `DESIGN_NOTES.md` B5에 한 줄 등재. 그러면 139행은 ⓐ/ⓑ 선택 규칙 두 문장으로 줄어든다.
- **[정보]** 139행의 "`CLAUDECODE`·`CLAUDE_CODE_ENTRYPOINT`를 지우고" — `CLAUDECODE`는 공식 env-vars 187행에 있고, `CLAUDE_CODE_ENTRYPOINT`는 env-vars 187,070B 전문 grep **0건**(문서 밖 변수). 동작은 10-28 r1 디스패치의 실측이므로 서술에 "(실측, `CLAUDE_CODE_ENTRYPOINT`는 공식 문서에 없음)" 단서를 붙이면 뒤에 같은 확인을 반복하지 않는다. 공식은 대신 `CLAUDE_CODE_CHILD_SESSION`(220행)과 `CLAUDE_CODE_FORCE_SESSION_PERSISTENCE`(299행 "even when this `claude` was launched from inside another Claude Code session")를 적는다 — ⓑ를 다음에 쓸 때 참고.

### F. 릴리스 정합 — **수정 필요 3건**, 확인 권장 2건

- **[수정 필요] F1** `HANDOFF.md`:27 — "그 뒤 `[Unreleased]`에 세 묶음이 쌓여 있다(**미시험, 태그 보류** — 다음 운행 뒤 `v0.2.3`)"가 바로 아래 28행 "①~③ 묶음의 첫 실운행 시험이었고 셋 다 문제 없이 동작했다"와 모순된다. 같은 "지금 상태" 절에서 한 줄은 미시험, 다음 줄은 시험 통과. — 제안: 27행의 괄호를 "(2026-11-02 PJT06 운행으로 시험 통과 — 교차검증 서명 뒤 `v0.2.3`)"로.
- **[수정 필요] F2** `ORCHESTRATION.md`:571~574·`tester.md`:41 vs `ORCHESTRATION.md`:21 — 새 규칙 두 개("최종 판정은 … **PM이 직접 전체 스위트를 연속 3회 실행**", "구현자 1명 + **PM의 전체 스위트 연속 3회**")가 같은 문서 21행 "PM 에이전트가 하지 않는 일 — **빌드·실행·테스트를 직접 돌리지 않는다**(무거운 Bash 금지) — 실행 전담 에이전트에게 위임"과 정면으로 어긋난다. PJT06에서는 PM 재현 3회가 실제로 작동했고(`embepjt/RUN_LOG.md` 106·115·128·134·136행) 이 검토도 그 결정에 반대하지 않는다 — 문제는 **문서가 두 말을 한다**는 것이다. 공식 근거 불필요(자기 정합). — 제안: 21행에 예외 한 구절 — "예외: **판정 목적의 전체 테스트 스위트 재현 실행**(tester 단계 운영 '병렬 호출과 최종 전체 실행', 소규모 수정 경로)은 PM이 직접 돈다 — 결과를 바꾸는 실행이 아니라 읽는 실행이다."
- **[수정 필요] F3** `ORCHESTRATION.md`:455~461 "fork mode" 인용 + `HANDOFF.md`:31 — HANDOFF 31행은 "`ORCHESTRATION.md` '알려진 한계'의 인용 정정은 **다음 릴리스 교차검증 첫 항목**"이라고 적어 두었고, 이번이 그 "다음 릴리스 교차검증"인데 요청서 §1~§3 어디에도 없다. 그대로 두면 `v0.2.3`은 **현재 공식 페이지에 없는 문장을 인용 부호 안에 넣은 채** 태그된다. 측정(sub-agents 116,225B 전문 grep): "removes the Agent tool" **0건**, `run_in_background` **0건**, "ask for the foreground" **0건**, "off by default" **0건**, "non-interactive mode with" **0건**. 현재 문장은 세 곳이다 — 919행 "**Interactive terminal session, VS Code, and desktop app sessions on your machine**: to let Claude wait for a subagent, turn off fork mode, which is on by default." / 1274행 "While fork mode is on, Claude also can't wait for a subagent in interactive terminal, VS Code, or desktop sessions on your machine. **Fork mode is on by default from Claude Code v2.1.302, and in an interactive terminal session from v2.1.232.**" / 1060행 "**`claude -p` and the Agent SDK**: the spawning subagent waits while fork mode is on. If you turn fork mode off, nested subagents start in the background instead." 따라서 ORCHESTRATION의 "`-p`·SDK에서는 기본 꺼짐"도 현재 문서와 다르다(CHANGELOG가 "어디서나인지 **미확정**"으로 남긴 바로 그 점 — 1274행이 "from v2.1.302" 무조건으로 답한다). 레버 `CLAUDE_CODE_FORK_SUBAGENT=0`(923~931행)과 `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`(943행 "Claude waits for subagents to finish … Background commands are off too")은 그대로 유효하다. 관찰법("`run_in_background` 파라미터 유무")은 문서 근거가 없는 **관측**이며 이 세션에서도 성립했다(2.1.316, 파라미터 없음). — 제안: 455~461행의 인용 두 문장을 위 919·1274·1060행 인용으로 교체하고 "(v2.1.232+)"를 "(v2.1.302부터 기본 ON, 인터랙티브 터미널은 v2.1.232부터 — 2026-11-02 curl 원문 116,225B)"로, 관찰법 줄에 "공식 문구 없음, 관측(10-20·11-02 두 세션)"을 명시. HANDOFF 31행의 "다음 릴리스 교차검증 첫 항목" 구절은 "2026-11-02 r1 F3에서 정정"으로. 요청서 §1 범위 밖이지만 **릴리스 정합(F)의 요청 안**이고 수정은 인용 교체뿐이라 "수정 필요"로 둔다 — 작성자가 r2에서 "다음 릴리스로 재이월"을 택하면 HANDOFF 31행만 고치면 된다(그 경우 `v0.2.3`이 틀린 인용을 싣는다는 사실은 CHANGELOG에 남긴다).
- **[확인 권장] F4** `CHANGELOG.md` 릴리스 규칙 1·2번 vs 이번 릴리스 계획 — 규칙은 "태그는 **시험을 거친 상태**에만", "시험 전 변경은 `[Unreleased]`". 이번 묶음은 ①~③(시험 통과)과 **11-02 교훈 9건(스킬 `smoke-round`는 "스킬 자체로는 아직 한 번도 실행되지 않았다", 요청서 §3)**을 한 릴리스 커밋에 싣는다. 문자 그대로면 교훈 9건은 미시험이므로 다음 `[Unreleased]`로 가야 하고, `v0.2.2`(2026-10-16, "PJT5 전 구간 실운행으로 시험했다" — 그 운행에서 추출한 스킬 5종을 포함) 선례는 "운행에서 추출한 문서·스킬 교훈은 그 운행이 시험"으로 읽었다. 둘 중 하나로 **명문화**해야 다음 릴리스에서 같은 질문이 또 나오지 않는다. — 제안(선례 쪽): 릴리스 규칙 2번에 한 문장 — "운행 **뒤** 그 운행에서 추출한 문서·스킬·에이전트 정의 변경은 그 운행을 시험으로 간주해 같은 릴리스에 싣는다. **스크립트·설정 변경**(실행 의미가 바뀌는 것)은 별도 실측 기록이 있어야 한다" — 이번 `checkpoint-commit.sh` 가드는 작성자 실측 + 이 검토의 재현(§2-B)으로 조건을 채운다. 사용자 결정 사항이면 r2에서 "사용자에게 묻는다"로 적어도 된다.
- **[확인 권장] F5** 릴리스 커밋 순서 — 하네스 `RUN_LOG.md` 101행 "사용자 커밋·`v0.2.3` 태그·푸시"는 CHANGELOG 규칙 2번의 **두 단계**(① 수정 커밋들은 `[Unreleased]`에 / ② `[Unreleased]` → `[0.2.3] - 날짜`로 바꾸는 **릴리스 커밋**에 태그)를 한 줄로 줄였다. r2 적용분(이 문서의 수정 필요 반영)이 커밋 ①, 그 뒤 CHANGELOG 제목만 바꾸는 커밋 ②에 태그가 맞다. 두 커밋을 하나로 합쳐도 규칙 2번의 "태그가 가리키는 커밋의 CHANGELOG에는 그 버전 항목이 있어야 한다"는 지켜지지만, 서명 뒤 `[Unreleased]` 제목 변경을 누가 하는지(작성자 r2 뒤? 사용자?)를 RUN_LOG 다음 항목에 한 줄로 정해 두길 권한다. 그 외 CHANGELOG 20행·HANDOFF 28행·README 102행·ORCHESTRATION 139행은 "v0.2.3 후보, 교차검증 ⓐ 대기"를 같은 말로 한다 — **정합**.

---

## 3. 요청서 밖에서 본 것 (diff 전량 대조)

- **[수정 필요] G1** `ORCHESTRATION.md`:271 "예산 힌트" — "PJT06 실측(Tier 1 sonnet …): 호출당 **170~230초·토큰 7~9만·도구 13~25회**". PJT06 `RUN_LOG.md`에 기록된 Tier 1 tester 수치는 세 건이다: G6 **110초**·73,285(92행), G4 **162초**·97,952(94행), G7 **227초**·73,580·**도구 13회**(114행). 170초는 구현자 #33(128행), 25회는 #32에 **준 예산 힌트**(113행 "예산 힌트 도구 25회")이지 실측이 아니다. 규칙 문서의 수치가 기록과 다르면 다음 PM이 그 범위로 예산을 잡는다. — 제안: "호출당 110~230초·토큰 7.3~9.8만(3건 기록), 도구 호출은 1건 기록(13회)"로. `tester.md`:41의 G7 수치(227 s, 73.6k, 13 tool calls, +25 tests, 887)는 114~115행과 **일치**(862→887 = 25).
- **[확인 권장] G2** `ORCHESTRATION.md`:573, `.claude/skills/dispatch-implementer/SKILL.md`:114, CHANGELOG 11-02 절 — "PJT06 3건(**#25** command 인자 형태, #31 …, #35 …)". PJT06 `RUN_LOG.md`에서 `command` 인자 형태 반박은 **#20**(75~76행, "구현자가 지시를 바로잡음: `servo_init`은 … `command={"1": 각도, …}` dict … **구현자가 옳고 PM 지시("float 하나")가 틀림**")이다. #25는 tester G2 디스패치 번호이고 반박 기록이 없다. #31(108행, DECISIONS 353행)·#35(136행)는 맞다. — 제안: 세 곳의 "#25" → "#20". 6/6이라는 결론은 바뀌지 않는다.
- **[정보] G3** `plan-review` §0 전제·ORCHESTRATION 539행의 사용자 인용 "제가 조금씩 수정하는 중에 검토가 섞이진 않았나요" — PJT06 `RUN_LOG.md` 73행은 "**PM 절차 공백(사용자 질문으로 드러남)**: 사용자 결정이 독립 검토 사이사이에 들어와 섞였다 … 교훈(하네스): 검토 시작 전에 '열린 사용자 질문 목록'을 비우고 들어가야 한다"로 **의역**만 남겼고 원문은 없다. 교훈 자체의 근거는 충분하다. "소폭 개정 5회"는 SPEC 4~6회차·TECH 4~6회차(46·54·57·64·69행)에서 셀 수 있다.
- **[정보] G4** 하네스 `RUN_LOG.md`:98 "실기기 [HW] 18개 사용자 확인(**미확인 1**: 멀티미터 대조)" — PJT06 137·143행은 "F608-11 멀티미터 대조·**F605-15 브라우저 백엔드만 미실시**", "F605-8 끊김 표시 환경상 확인 불가"로 미확인 2 + 환경상 불가 1이다. append-only 원칙상 고치지 않고 다음 항목에서 바로잡으면 된다. 교훈 내용에는 영향 없다.
- **[정보] G5** `CODING_GUIDE.md` §2.3 — "3.6이면 `dataclasses`·`from __future__ import annotations` 금지"는 맞다(둘 다 3.7 추가). 사본 동기화만의 변경이라 공식 문서 대상이 아니다.
- **[정보] G6** `DESIGN_NOTES.md` B6 — "TECH_SPEC 1,288행(218KB)"은 10-30 시점 수치이고 현재 `embepjt/TECH_SPEC.md`는 222,590B다. 시점이 적혀 있으니 그대로 둔다.
- **[정보] G7** 개행 — 변경 15파일 전부 작업트리 CRLF(홀로 LF 0, 끝 개행 있음), 색인 LF(`i/lf w/crlf`, `core.autocrlf=true`). 작성자의 "모두 CRLF 보존" 보고와 일치. 이 문서도 CRLF로 저장했다.

---

## 4. 집계와 판정

| 등급 | 건수 | 항목 |
|---|---|---|
| **수정 필요** | **5** | C(SendMessage "불가" → 공식과 다른 방향, 미실측으로 한정) / F1(HANDOFF 27 "미시험" 잔존) / F2(PM "테스트 직접 안 돈다" vs 새 규칙 "PM이 3회 돈다") / F3(fork mode 인용 — 현재 페이지에 없는 문장, HANDOFF가 이번 검토에 예약) / G1(예산 힌트 수치가 기록과 다름) |
| **확인 권장** | **6** | A(`.scratch/` gitignore 확인 줄) / B③(`.gitattributes` 불필요 — 색인 LF 측정) / E(검토 절차의 스킬화는 다음 릴리스 후보 등재) / F4(릴리스 규칙에 "운행 추출 교훈 = 시험" 명문화 또는 사용자 결정) / F5(릴리스 커밋 2단계 주체) / G2(#25 → #20) |
| **정보** | **13** | A 2(description·규격 일치, spec-kit 비유 미확인), B 2(재현 결과, allow·team-lead 정합), D 2(git 의미론, 20행 `main`), E 2(613행, `CLAUDE_CODE_ENTRYPOINT` 문서 밖), G3·G4·G5·G6·G7 |
| **이상 없음(축)** | A, B ①②, D | |

**가장 중요한 발견 3개**: ① **F3** — 이번 릴리스가 태그할 ORCHESTRATION이 현재 공식 페이지에 없는 fork mode 문장을 인용 부호 안에 싣고 있고, HANDOFF가 "이번 교차검증 첫 항목"으로 예약했는데 요청서에서 빠졌다(현재 문장 세 개를 §2-F3에 옮겨 두었다 — 교체만 하면 된다). ② **F2** — 새 규칙이 PM에게 전체 스위트 실행을 맡기는데 같은 문서 21행이 그것을 금지한다(예외 한 구절). ③ **C** — "압축 뒤 재개 불가"는 공식이 "transcript는 남고 ID로 재개된다"고 적는 것과 반대 방향이라 "미실측"으로 내려야 한다.

**판정**: 수정 필요 6건은 전부 **문구 교체·수치 정정·예외 한 구절** 수준이고 결정(스킬 신설, 소규모 수정 경로, 검토자 개설 ⓐ/ⓑ, PM 전체 실행)을 뒤집는 것은 없다. r2에서 적용 단위로 받으면 r3에서 서명할 수 있다고 본다.

---

## 5. 비용

검토자 세션: 사용자 입력 2회(역할 결정 1회 + 시작 지시 1회), 도구 호출 약 60회(curl 9·WebFetch 6·저장소/프로젝트 grep·재현 1회), 약 50분(15:47 세션 시작, 16:01 r0 수신, 이 문서까지). 서브에이전트 0회.

---

## 출처

- 공식 문서(curl 원문, 2026-11-02 16:00~16:10 수신, 스크래치 `official-docs/`): `https://code.claude.com/docs/en/{sub-agents,skills,cli-reference,settings,permissions,hooks,memory,best-practices,env-vars}.md` — 바이트 수는 §0. 인용 행 번호는 그 원문 기준.
- WebFetch(요약기): 같은 URL의 HTML, sub-agents·skills는 두 구간(0~100,000 / 100,000~끝)으로 전량.
- 저장소: 하네스 `git diff`·`git status --porcelain`·`git ls-files --eol`·`.claude/settings.json`·`.gitignore`·`scripts/install-into-project.sh`; PJT06 `embepjt/RUN_LOG.md`(46~146행)·`DECISIONS.md`(절차-D5 381~388행, 기본값-D7 331~353행)·`.gitignore`.
- 재현: 스크래치 `guard-test/repo`(빈 저장소 → 첫 커밋 → 재실행), 결과 §2-B.
