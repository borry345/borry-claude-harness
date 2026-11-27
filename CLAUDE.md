# CLAUDE.md

이 파일은 **지도**다 — 내용을 복제하지 않고, 카테고리별로 원본이 어디 있는지만 가리킨다.
수정할 게 있으면 이 파일이 아니라 해당 원본 문서를 고친다.

## 필수 선행 읽기 (순서대로)

1. `HANDOFF.md` — 직접 열지 않는다. 읽지 않은 인수인계 쪽지가 있으면 세션 시작 때 본문이 맥락에 들어온다.
2. `ORCHESTRATION.md` — 항상 읽는다 (팀 구조, 권한 경계, 정책).
3. `CODING_GUIDE.md` — 항상 읽는다 (코드 스타일 규칙).

## 카테고리별 지도

| 카테고리 | 원본 위치 | 비고 |
|---|---|---|
| 기억과 연속성 | `HANDOFF.md`(사용자가 인수인계를 요청할 때 쓰는 쪽지) + `INCIDENTS.md`(아직 장치로 옮기지 못한 실수의 대기열) + `logs/`(훅이 쓰는 실패·차단 기록) + `open-items` 플러그인(진행 중인 과정) | 세션 시작 알림이 인수인계 쪽지의 상태와 열린 사고를 알려 주고, 결정은 프로젝트의 기획 문서에서, 진행 중인 과정은 `open-items`가 보여 준다. `INCIDENTS.md`는 열지 않고 `incidents` 스킬의 명령으로만 다룬다 |
| 변경 통제 | `.claude/settings.json`(permissions.ask) + [dispatch-implementer 스킬 "체크포인트와 의미 있는 커밋"](.claude/skills/dispatch-implementer/SKILL.md#체크포인트와-의미-있는-커밋) | `git commit/tag/push/reset`, `npm install` 등은 프롬프트가 아니라 실제 승인 게이트로 강제됨 |
| 고위험 행동 차단 | `.claude/settings.json`(permissions.ask/allow) | 도구 권한 레벨의 기술적 강제 — 소프트 제약이 아님 |
| 문서 생성 통제 | `.claude/settings.json`(hooks) + `scripts/harness-hook.py` | 등록되지 않은 위치에 새 md를 만들면 훅이 멈추고 수정·생성·생략 중 하나를 고르게 한다. 프로젝트 고유 문서는 `.claude/md-allowlist.txt`에 "경로  # 역할 한 줄"로 등록한다 |
| 줄바꿈 | `.gitattributes` | 저장소 안에서 LF로 통일한다. 훅이나 수작업으로 맞추지 않는다 |
| 플러그인 | `plugins/open-items` | 진행 상태 패널. 설치 명령은 `README.md` |
| 개발 작업 안전 | [dispatch-implementer 스킬 "구현 에이전트 디스패치 원칙"](.claude/skills/dispatch-implementer/SKILL.md#구현-에이전트-디스패치-원칙-파일-소유권) + [ORCHESTRATION.md "루프/폭주 방지 정책"](ORCHESTRATION.md#루프폭주-방지-정책) | 파일 소유권, 스크래치 디렉터리 격리, 3-strikes 재시도 상한 |
| 반복 절차 | `.claude/skills/*/SKILL.md` | **필수 읽기 아님** — 필요할 때 로드된다. 디스패치 골격(`dispatch-implementer`), 사고 대기열 다루기(`incidents`), 사고 정리 표 양식(`incidents-summary`), 기준선 전달(`baseline-handoff`), 푸시 전 점검(`pre-push-check`), 기획 문서 교차 점검(`plan-review`), 수동 스모크 라운드(`smoke-round`), tester 단계 운영·독립 검증(`tester-round`), 릴리스 교차검증(`release-review`), 프로젝트 문서 이름·위치와 PRD 분기(`project-docs`), 기획 문서의 결정 이유·한계 양식(`spec-writing`), 세션 분리·종료 점검(`pm-session`), 인수인계 쪽지 쓰기(`handoff-writing`), Claude Code 동작 실측 기록(`claude-code-facts`), 화면 목업 먼저 보이기(`ui-mockup`). 절차를 `ORCHESTRATION.md`에 더 쌓지 말고 여기에 둔다 — 그 파일은 매 세션 전량 로드된다 |
| 코드 스타일/아키텍처 | `CODING_GUIDE.md` | 최소 수정 원칙, 네이밍, 에러 처리, 로깅, 시크릿 관리 |
| 사용자와 프로젝트 맥락 | *(하네스 레벨엔 의도적으로 없음)* — 각 프로젝트 루트의 `PRD.md`(있는 경우)/`SPEC.md` 또는 `spec/`/`TECH_SPEC.md` 또는 `tech/`(큰 프로젝트는 분할 — `project-docs` 스킬) | 하네스는 특정 프로젝트에 종속되지 않는다는 원칙([project-docs 스킬 "문서 네이밍·배치·작업트리 규칙"](.claude/skills/project-docs/SKILL.md#문서-네이밍배치작업트리-규칙)) 때문에 여기 두지 않음 |
| 차기 설계 논의 | `DESIGN_NOTES.md` | **필수 읽기 아님** — 확정된 정책이 아니라 "다음 버전이라면" 가정의 백로그. 필요할 때만 열어본다 |
| 옛 실행 기록 | `RUN_LOG.md` | **읽지 않는다** — 2026-11-21 이전의 실행 기록이고 더 쓰지 않는다. 훅이 읽기를 막는다. 옮기지 못한 실수는 `INCIDENTS.md`, 옮긴 실수의 원인과 해결과 결정은 기획 문서(하네스 자체는 커밋 메시지) |
| 사고 정리 표 | `INCIDENTS_SUMMARY.md` | **필수 읽기 아님** — 하네스 검토를 시작할 때 `incidents-summarizer`가 덮어쓰는 표(열린 사고와 지난 릴리스 뒤 커밋을 묶어 센 것). 윗줄의 정리 시각과 범위로 낡았는지 본다. 양식은 `incidents-summary` 스킬 |
| 검토 이력 | `reviews/<날짜>-<버전>-r<N>-<역할>.md` | **필수 읽기 아님** — 릴리스 교차검증(공식 문서 기준으로 다른 PM 세션이 하네스 변경을 검증한 왕복)의 근거 기록. 한 시점 스냅샷이라 덮어쓰지 않고 파일을 쌓는다. 확정 결과는 그 변경의 커밋 메시지가 소유하고, 절차와 4문서 상한은 `release-review` 스킬 |
| 하네스 설치 | `scripts/install-into-project.sh` | 프로젝트 루트에 설치해야 이 `CLAUDE.md` 자동 로드·`settings.json` 승인 게이트·체크포인트 스크립트가 켜진다. 기존 파일은 덮어쓰지 않는다 |
| PM 행동·작업 종료 점검 | [ORCHESTRATION.md "PM 행동 규칙"](ORCHESTRATION.md#pm-행동-규칙), ["PM 세션 운영"](ORCHESTRATION.md#pm-세션-운영), ["모델 지정 규칙"](ORCHESTRATION.md#모델-지정-규칙) + `pm-session` 스킬(세션 분리·종료 점검), `plan-review` 스킬(기획 문서 독립 검토), `tester-round` 스킬(tester 단계 운영·독립 검증) | 사용자 결정은 한 번에 하나씩(무응답≠동의), 결정 확정 → 같은 턴에 소유 문서 개정, SPEC·TECH_SPEC 확정 직후 트리거형 교차 검토, 완료 보고 전 점검 항목, tester 비용 통제 |

새 카테고리가 필요해지면, 내용을 이 파일에 직접 쓰지 않는다 — 적절한 원본 문서(기존 문서 또는
신규 문서)를 먼저 정한 뒤, 이 표에 한 줄만 추가한다.

**배치 주의**: 이 하네스를 실제 프로젝트 루트에 복사해 넣을 때는, 이 `CLAUDE.md`도 (다른
하네스 문서들과 함께) 그 프로젝트의 최상위 루트에 위치해야 Claude Code가 자동으로 읽는다 —
하위 폴더에만 있으면 자동 로드되지 않는다.
