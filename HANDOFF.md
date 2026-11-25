# 세션 인수인계

새 세션은 이 문서부터 읽는다. 여기에는 세션이 바뀌면 끊기는 것만 있다. 규칙은 `ORCHESTRATION.md`, 결정의 현재 상태는 프로젝트의 기획 문서(`SPEC.md`·`TECH_SPEC.md`), 진행 상태는 `open-items`, 사고는 `INCIDENTS.md`가 맡는다.

## 세션을 시작할 때 확인할 것

- 세션 맨 앞에 "하네스 훅 경고"가 있으면 그것부터 해결한다 — 훅이 꺼져 있다는 뜻이다.
- 하네스가 프로젝트 루트에 설치돼 있는가(`CLAUDE.md`, `.claude/`, `scripts/`). 옆 폴더에 두고 작업하면 자동 로드, 승인 게이트, 훅, 체크포인트가 전부 꺼진다.
- Agent 도구의 목록에 커스텀 에이전트가 보이는가. `tester`만 빠진 세션이 있었다. 안 보이는 에이전트는 우회 경로로 부르게 되고, 그때는 도구 제한이 적용되지 않는다.
- Agent 도구에 `run_in_background` 파라미터가 있는가. 없으면 하위 에이전트가 백그라운드로 돌고 완료 알림으로 돌아오는 세션이다.
- 현재 세션 모델이 [ORCHESTRATION.md "모델 지정 규칙"](ORCHESTRATION.md#모델-지정-규칙)의 PM 기준에 맞는가.

## 읽는 순서

1. `ORCHESTRATION.md`
2. `CODING_GUIDE.md`
3. 프로젝트의 기획 문서 — 나뉘어 있으면 `spec/README.md`·`tech/README.md` 색인에서 필요한 파일만, 단일 파일이면 필요한 절만. 진행 상태는 `open-items`가 보여 준다(이전 세션의 목록은 `adopt`로 이어받는다). `INCIDENTS.md`는 시작할 때 읽지 않는다.

## 하네스 자체를 고칠 때

- 프로젝트의 코드와 문서를 하네스 폴더 안에 두지 않는다.
- 운행이 끝나 하네스를 고칠 일이 생기면, 고치기 전에 후보와 근거 표를 사용자에게 먼저 보인다(`release-review` 스킬).
- 변경과 그 결정의 이유는 `CHANGELOG.md`의 `[Unreleased]`에 적고, 고친 뒤 `python scripts/lint-harness.py`를 돌린다.
