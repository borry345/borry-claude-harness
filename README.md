# borry-claude-harness

Claude Code 위에서 **PM 세션(사용자와 대화하는 세션)이 전문 서브에이전트들을 조율해 프로젝트를
진행**하게 하는 하네스다. 코드가 아니라 문서·에이전트 정의·권한 설정·스킬·훅 스크립트(와 플러그인 하나)로 이루어져 있고, 어떤
프로젝트 루트에 설치해도 그대로 동작한다. 프로젝트 콘텐츠(코드, 프로젝트별 스펙)는 담지 않는다.

- 가장 먼저 할 일 → [1. Quick start — 설치](#1-quick-start--설치)
- 설치 뒤 어떻게 굴러가는지 → [2. 사용 가이드 — 워크플로우](#2-사용-가이드--워크플로우)
- 규칙의 원본은 `CLAUDE.md`(PM의 규칙, 자동으로 실림)와 `coding-guide` 스킬(만들어지는 코드의 규칙, 구현자·team-lead·tester의 정의가 싣는다)이다. 이 README는
  진입용 요약이며 규칙을 새로 정하지 않는다 — 둘이 다르면 원본 문서가 맞다.

## 1. Quick start — 설치

**전제**: Claude Code, git, POSIX 셸(`sh` — Windows는 Git Bash), Python 3(`python`이 PATH에 있어야 한다 —
훅과 린트가 이것으로 돈다. 표준 라이브러리만 쓴다). 설치 대상은 **프로젝트 루트이며
git 저장소**여야 한다(승인 게이트와 체크포인트 커밋이 git 위에서 동작한다). 플러그인(1-4)을 쓰려면
Claude Code 2.1.287 이상이 필요하다.

### 1-1. 하네스를 받는다 (프로젝트 바깥에)

```sh
git clone https://github.com/borry345/borry-claude-harness.git
```

하네스 클론은 프로젝트 폴더 **안에 두지 않는다**. 형제 폴더나 별도 위치에 둔다.

### 1-2. 프로젝트 루트에 설치한다

```sh
sh <하네스 폴더>/scripts/install-into-project.sh <프로젝트 루트>
# 이미 있는 파일을 덮어쓰려면: ... <프로젝트 루트> --force
# 플러그인(open-items)을 켜지 않으려면: ... <프로젝트 루트> --no-plugins
```

스크립트는 다음을 프로젝트 루트에 **복사**한다(이미 있는 파일은 `--force` 없이는 건너뛴다):

| 복사되는 것 | 역할 |
|---|---|
| `CLAUDE.md` | PM(주 세션)의 규칙 — Claude Code가 자동 로드한다. 반드시 프로젝트 **최상위** 루트에 있어야 한다 |
| `HANDOFF.md` | 빈 인수인계 쪽지. 사용자가 인수인계를 요청할 때 PM이 채운다. 이미 있으면 `--force`로도 덮어쓰지 않는다 |
| `.claude/agents/*.md` | 전문 에이전트 9종 정의 (spec-writer, tech-spec-writer, implementer, team-lead, tester, doc-writer, agent-builder, plan-reviewer, incidents-summarizer) |
| `.claude/skills/*/SKILL.md` | 반복 절차·참조 스킬 (필요할 때만 로드) |
| `.claude/settings.json` | 권한 설정 — `git commit/tag/push/reset`, `npm install` 등 **승인 게이트**, `.env` 읽기·강제 푸시 **차단** — 과 훅 여섯 개의 연결 |
| `.claude/hook-messages.md` | 훅이 모델과 사용자에게 내보내는 문구 전부. 절 하나가 문구 하나이고, 훅이 이름으로 찾아 그대로 내보낸다. 2-6 |
| `.gitattributes` | 줄바꿈 — `* text=auto`로 저장소 안은 LF로 통일하고, `*.sh`·`*.py`는 어느 컴퓨터에서든 LF로 꺼낸다. 대상에 이미 있으면 건드리지 않는다 |
| `.rgignore` | Grep 도구(ripgrep)의 검색 제외 파일 — `HANDOFF.md` 한 줄. 경로 없이 검색해도 쪽지 줄이 결과에 나오지 않는다(Read는 계속 승인 요청). 대상에 이미 있으면 덮어쓰지 않고 `HANDOFF.md` 줄이 없을 때만 덧붙인다 |
| `scripts/checkpoint-commit.sh` | team-lead가 통합 직후 남기는 체크포인트 커밋 스크립트 |
| `scripts/harness-hook.py`, `scripts/harness_hook/` | `settings.json`의 훅이 부르는 스크립트(`python` 필요)와 그 부품 폴더. 무엇을 하는지는 2-6 |
| `scripts/handoff.py` | `HANDOFF.md`의 윗줄 세 칸(작성 시각, 쓴 세션, 기준 커밋)을 찍는 도구. `status`, `written --session <id 앞 8자>`(그때의 `git rev-parse HEAD`도 찍는다), `clear`(본문을 빈 양식 문장으로 되돌리고 세 칸을 비운다). 훅이 상태 판정과 커밋 수 세기를 이 파일에서 불러 쓴다 |
| `scripts/lint-harness.py` | 지시 문서 린트 — 없는 스킬·경로·절 참조, 머리말 결함, 섞인 줄바꿈 등(ERROR)과 분량·중복(BUDGET). 하네스 저장소에서는 스크립트·설정·README에 적힌 낡은 경로와 이름, 설치 스크립트가 빠뜨린 `scripts/` 항목도 본다. `python scripts/lint-harness.py` |
| `scripts/incidents.py` | 장치로 옮기지 못한 실수의 대기열을 다루는 도구. list, add, again, close |
| `scripts/split-doc.py` | 큰 기획 문서를 제목 단위로 폴더에 나누는 도구. 기본 실행은 자를 곳만 보여 주고 쓰지 않는다. 쓴 뒤 다시 이어 붙여 원본과 바이트 단위로 같은지 확인한다. `python scripts/split-doc.py SPEC.md --out spec` |

복사되지 **않는** 것: 하네스 자체의 이력과 메모(`DESIGN_NOTES.md`, `INCIDENTS.md`, `INCIDENTS_SUMMARY.md`, `RUN_LOG.md`, `reviews/`, `.git`)와
플러그인(`plugins/` — 프로젝트 파일이 아니라 claude 설정에 따로 설치한다, 1-4).
`.claude/settings.json`은 기존 파일이 있으면 `--force`로도 덮어쓰기 전에 직접 병합 여부를 판단한다
(스크립트가 차이를 경고한다).

이미 설치된 프로젝트의 `HANDOFF.md`가 옛 고정 점검표이면(윗줄에 `작성 시각:`·`쓴 세션:`이 없으면) 세션 시작 때 "옛 형식" 안내가 나온다. 윗줄이 `작성 시각:`·`읽은 시각:`·`쓴 세션:`인 옛 쪽지는 그대로 읽힌다(읽은 시각은 쓰지 않고, 커밋 수는 작성 시각으로 센다). 다음에 쪽지를 쓸 때 새 양식으로 바뀐다.
`python scripts/handoff.py clear`를 실행하면 새 빈 양식으로 바뀐다(옛 내용은 지워진다). 한 번만 하면 된다.

스크립트는 끝에서 `open-items`를 그 프로젝트에 켜고(1-4), 대상의 `.gitignore`에 비밀정보 줄(`.env`·`*.pem` 등)이 없으면 덧붙이고, `.scratch/`·`OPEN_ITEMS/`·`logs/` 줄이
없으면 알려 준다.

### 1-3. 설치를 확인한다

프로젝트 루트에 아래가 있으면 된다.

```text
<프로젝트 루트>/
├── CLAUDE.md
├── HANDOFF.md
├── .gitattributes
├── .rgignore
├── .claude/
│   ├── agents/      (9개 .md)
│   ├── skills/      (스킬마다 폴더 1개)
│   ├── hook-messages.md
│   └── settings.json
└── scripts/
    ├── checkpoint-commit.sh
    ├── harness-hook.py
    ├── harness_hook/        (훅의 부품 .py 파일들)
    ├── handoff.py
    ├── lint-harness.py
    ├── incidents.py
    └── split-doc.py
```

`.claude/settings.json`에 `harness-hook.py`가 들어 있어야 훅이 켜진다. 세션을 열었을 때 맨 앞에
"하네스 훅 경고"가 보이면 훅이 꺼져 있다는 뜻이니 그것부터 해결한다(2-6의 `selfcheck`).

### 1-4. 플러그인을 켠다 (open-items는 설치기가 켠다)

하네스 저장소는 플러그인 설치 목록(`.claude-plugin/marketplace.json`, 이름 `borry-claude-harness`)을
겸한다. 설치기는 마지막에 `open-items`를 **그 프로젝트에만** 켠다(`--scope local` — 프로젝트의
`.claude/settings.local.json`에 기록되며 커밋되지 않는다). `claude`가 없거나 마켓플레이스가 이 컴퓨터에
등록돼 있지 않아 실패하면 설치기는 멈추지 않고 직접 할 명령을 출력하며, 이때 `open-items`는 아직 켜지지 않은 것이다.
켜지 않으려면 `--no-plugins`(또는 환경변수 `HARNESS_NO_PLUGINS=1`)를 준다.

```sh
claude plugin marketplace add <하네스 폴더>      # 컴퓨터에 한 번
# 아래는 프로젝트 루트에서
claude plugin install open-items@borry-claude-harness --scope local
```

| 플러그인 | 하는 일 |
|---|---|
| `open-items` | 계획(계층 목록)·사용자 결정 대기·미룬 일을 세션별 파일 `OPEN_ITEMS/<날짜>-<세션 id 앞 8자>.md`에 두고, 옆 패널과 입력창 위 한 줄로 사용자에게 보이며, 열린 항목이 있으면 프롬프트마다 짧게 PM에게 다시 알린다. PM은 도구 `open_items`로 쓴다 |

- 그 프로젝트의 설정에서 켜져 있지 않으면 세션을 열 때 `selfcheck`가 경고와 켜는 명령을 한 줄로 낸다(2-6). `--plugin-dir`로 연 세션은 설정에 흔적이 없어 같은 줄이 나오니 무시한다.
- 하네스를 설치하지 않은 프로젝트에서 `open-items`를 쓰려면: 한 세션만이면 `claude --plugin-dir <하네스 폴더>\plugins\open-items`로 연다. 그 프로젝트에서 계속 쓰려면 위 `install` 명령을 그 프로젝트 루트에서 실행한다.
- `--scope user`로는 일부러 설치하지 않는다. 그러면 하네스와 무관한 모든 세션에도 `open-items`의 계획 관문(열린 단계가 없으면 `Edit`·`Write` 거부)이 걸린다.
- 자세한 동작은 `plugins/open-items/README.md`에 있다.
- 이미 설치한 프로젝트는 `.claude/settings.json`과 `scripts/harness-hook.py`, `scripts/harness_hook/`이 갱신되지 않는다(`--force` 없이는 건너뛴다). 셋을 함께 하네스 것으로 맞춘다: `permissions.deny`에 남은 `Edit(CLAUDE.md)` 등 지시 문서 승인 규칙은 지우고 `permissions.ask`에 넣는다(deny가 남으면 편집 도구로도 고칠 수 없다). 훅 코드 승인 규칙(`Edit(scripts/harness-hook.py)`·`Edit(scripts/harness_hook/**)`)도 `permissions.ask`에 넣는다. 훅이 옛 것이면 승인 규칙을 셸 명령(`echo >> CLAUDE.md`)이 지나간다. `permissions.deny`에는 `Agent(general-purpose)`·`Agent(claude)`도 더한다 — 빠지면 정의가 없는 범용 에이전트가 `CLAUDE.md`를 받고 일할 수 있고, 세션 시작 때 `selfcheck`가 한 줄로 알린다.
- 이미 설치한 프로젝트의 옛 `CLAUDE.md`는 `--force` 없이는 갱신되지 않는다. 옛 `ORCHESTRATION.md`는 설치 때 지워지지 않으니(설치 스크립트가 안내를 출력한다) 새 `CLAUDE.md`로 바꾼 뒤 직접 지운다. 옛 `CODING_GUIDE.md`도 같다 — 코드 규칙은 `coding-guide` 스킬로 옮겼으니, 옛 `CLAUDE.md`의 `@CODING_GUIDE.md` 줄과 함께 직접 지운다.
- 이미 설치한 프로젝트를 갱신할 때는 `scripts/harness-hook.py`, `scripts/harness_hook/` 폴더, `scripts/handoff.py`, `.claude/hook-messages.md`, `.claude/settings.json`을 한 묶음으로 바꾼다. 섞이면 인수인계 쪽지 알림이 기본 문구로 나오거나 조용히 사라진다.
- `doc-gate`를 켜 둔 프로젝트는 그 프로젝트 루트에서 `claude plugin uninstall doc-gate@borry-claude-harness --scope local`로 끈다.

### 1-5. 프로젝트 루트에서 Claude Code를 열고 workspace trust를 수락한다

- `CLAUDE.md`가 자동 로드되면 PM의 규칙이 맥락에 들어온다. 인수인계 쪽지(`HANDOFF.md`)는 세션 시작 알림이 있을 때만 연다 — 알림은 작성 시각, 쓴 세션, 그 뒤 쌓인 커밋 수만 알리고, 본문은 Read 도구로 열어 사용자 승인을 받아야 읽는다.
- `permissions.deny`·`ask`(차단·승인 게이트)는 즉시 적용되지만, **`permissions.allow`(체크포인트 커밋
  자동 실행)와 `env`는 폴더 trust를 수락한 뒤에만 적용된다.** 수락 전에는 체크포인트도 승인 프롬프트가 뜬다.
- PM 세션 모델은 fable(가능하면), 아니면 opus로 연다. 하위 에이전트 모델은 PM이 호출할 때 `model` 인자로 넘긴다.

### 1-6. 프로젝트 전용 문서를 만든다

설치본에는 프로젝트 문서가 없다. `INCIDENTS.md`는 첫 사고를 적을 때 `incidents.py add`가 만든다.
`SPEC.md`(필요하면 `PRD.md`, `TECH_SPEC.md`)는 아래 워크플로우에서
에이전트가 만든다. 그 밖에 프로젝트가 돌면서 생기는 것:

- `.claude/md-allowlist.txt` — 프로젝트 고유 문서를 등록하는 파일(한 줄에 `경로  # 역할 한 줄`). md 가드가
  멈춘 뒤 "생성"을 고를 때 쓰고, 이 파일의 수정은 승인 프롬프트를 거친다.
- `logs/` — 훅이 쓰는 반복 실패 기록(`tool-failures.tsv`)과 훅이 막은 호출의 기록(`guard-blocks.tsv`). `python scripts/harness-hook.py block-report`가 둘을 한 화면으로 요약한다. 사람도 에이전트도 쓰지 않는다.
- `OPEN_ITEMS/` — `open-items` 플러그인이 만드는 세션별 진행 목록.
- `.gitignore`에는 `.scratch/`·`OPEN_ITEMS/`·`logs/`를 넣는다(비밀정보 줄은 설치 스크립트가 넣는다). `OPEN_ITEMS/`와 `logs/`는 git에 올라가지 않으므로, 컴퓨터를 옮길 때 기록을 이어 가려면 폴더째 따로 복사한다.

기록 파일은 하나가 한 가지 역할만 맡는다 — 같은 내용을 두 곳에 적지 않는다.

| 파일 | 담는 것 | 쓰는 쪽 |
|---|---|---|
| `HANDOFF.md` | 큰 그림과 다음 세션의 시작점 — 어디까지 왔는가, 어디서 시작하는가, 먼저 읽을 문서, 조심할 것, 커밋 안 된 작업. 사용자가 인수인계를 요청할 때 통째로 고쳐 쓴다(쌓지 않는다). git에 올라간다 | PM (편집 도구, 승인 창) |
| `open-items` 목록(`OPEN_ITEMS/`) | 진행 중인 과정 — 계획의 단계, 사용자 결정 대기, 미룬 일, 묻고 답한 지난 기록. git에 올라가지 않는다 | PM (도구 `open_items`) |
| `SPEC.md`·`TECH_SPEC.md` | 무엇을 정했고 왜 그랬는가(결정과 이유 한 줄), 알려진 한계 | spec-writer·tech-spec-writer (PM이 개정을 지시) |
| `INCIDENTS.md` | 아직 장치로 옮기지 못한 실수와 횟수. `incidents.py`로만 다룬다(`incidents` 스킬). 옮기면 지우고 원인·해결은 커밋 메시지가 남긴다 | PM |
| `INCIDENTS_SUMMARY.md` | 하네스 검토 때 정리 에이전트가 덮어쓴 사고 정리 표 | incidents-summarizer |
| `logs/` | 반복 실패와 훅이 막은 호출의 자동 기록 | 훅 |

### 흔한 실수

- **하네스 폴더를 옆에 두고 프로젝트에서 작업하기** — `CLAUDE.md` 자동 로드, 승인 게이트, 체크포인트가
  전부 꺼진다. 반드시 프로젝트 루트에 설치한다.
- **하네스 폴더 안에 프로젝트를 만들기** — 다음 프로젝트에 재사용할 때 다시 정리해야 한다.
- **python이 없거나 `settings.json`을 병합하지 않은 채 쓰기** — 훅이 전부 꺼진다(md 가드,
  디스패치 검사 등). python이 안 돌면 세션을 열 때 경고가 나오지만, 기존 `settings.json`에
  하네스의 `hooks` 블록을 병합하지 않았다면 경고하는 훅도 없다 — `settings.json`에 `harness-hook.py`가 있는지 직접 본다.
- **하네스 업데이트**: 하네스 클론에서 `git pull` 뒤 같은 스크립트를 `--force`로 다시 실행한다.
  프로젝트 쪽 `settings.json`을 손봤다면 덮어쓰기 전에 병합한다.

## 2. 사용 가이드 — 워크플로우

### 2-1. 큰 틀 — 사용자 입장에서 본 흐름

```text
⓪ 설치 ─▶ ① 자연어 명세 ─▶ ② 명세화 ─▶ ③ 기획 문서 독립 검토 ─▶ ④ 구현 ─▶ ⑤ 통합 테스트 ─▶ ⑥ 마감 ─▶ (필요시) ⑦ 릴리스 교차검증
                                                                 ▲              │
                                                                 └── 실패 재작업 ┘
```

| 단계 | 사용자가 하는 것 | PM과 에이전트가 하는 것 | 나오는 것 |
|---|---|---|---|
| **⓪ 설치** | 1장대로 프로젝트 루트에 설치하고, 그 루트에서 Claude Code를 연다 | PM의 규칙인 `CLAUDE.md`가 실린다 | 설치본 |
| **① 자연어 명세** | 만들고 싶은 것을 말로 설명한다. 완벽할 필요 없다. README 같은 문서를 직접 쓸지 이때 정한다 | PM이 되묻고, 규모가 크거나 목표가 흐리면 PRD 단계를 제안한다 | (대화) |
| **② 명세화** | PM이 하나씩 묻는 미확정 사항에 답한다. 답하지 않은 항목은 확정되지 않는다. 화면이 걸린 결정은 PM이 먼저 "목업을 만들까요?"를 묻고, 승인하면 목업을 보고 정한다 | 화면이 걸리면 sonnet 서브에이전트가 정적 HTML 목업을 먼저 만들고(`ui-mockup` 스킬), spec-writer가 `SPEC.md`(필요하면 `PRD.md` 먼저), 기존 코드·외부 프로토콜이 핵심이면 tech-spec-writer가 `TECH_SPEC.md`를 쓴다. 확정된 결정은 바로 문서에 반영한다 | `SPEC.md`, `TECH_SPEC.md` |
| **③ 기획 문서 독립 검토** (규모가 크면) | 검토 결과 중 결정이 필요한 것만 답한다. 프로젝트가 크면 PM의 제안에 따라 구현을 **새 세션**에서 이어갈지 정한다 | 맥락 없는 독립 에이전트가 PRD·SPEC·TECH_SPEC을 서로 대조하고, PM이 선별해 소유 에이전트에게 개정시킨다. 2라운드가 상한 | 확정된 명세 |
| **④ 구현** | 승인 프롬프트(`git commit`, `npm install` 등)에 응답한다 | PM이 기능별 구현자를 디스패치하고 team-lead가 통합·체크포인트 커밋 | 동작하는 코드 |
| **⑤ 통합 테스트** | 같은 기능이 3회 연속 실패하면 어떻게 할지 정한다 | tester가 수용 기준별로 검증하고, 실패는 ④로 돌려 재작업. 위험한 기능은 독립 검증 모드를 한 번 더 | 기능별 pass/fail |
| **⑥ 마감** | 자동 검증이 못 닿는 항목(브라우저, 외부 서비스 설정)을 직접 확인하고, 커밋·태그·푸시를 승인한다 | doc-writer가 사용자용 문서를 쓰고, PM이 종료 체크리스트(작업트리·시크릿·스크래치 정리·검증 한계 명시)를 거쳐 보고한다 | 사용자용 문서, 커밋 |
| **⑦ 릴리스 교차검증** (필요시, 하네스 업데이트) | 검토용으로 **다른 PM 세션**을 연다 | 이번 운행에서 얻은 하네스 레벨 교훈을 하네스 저장소에 태그 없는 커밋으로 반영하고, 그 변경을 만들지 않은 다른 PM 세션이 공식 문서 기준으로 검증한다(`reviews/`). 시험을 거친 뒤 태그하고, 프로젝트의 설치본을 `--force`로 동기화한다 | 하네스 새 버전, 동기화된 설치본 |

- ②와 ③은 작은 프로젝트면 한 번에 지나간다. ③은 기능 10개 이상, 수용 기준 100개 이상, 스펙 개정 2회 이상,
  또는 확정된 결정 중 아직 문서에 반영되지 않은 것이 있을 때만 돈다.
- ④와 ⑤는 기능 묶음마다 반복된다. 큰 프로젝트는 PM이 ③ 끝에서 세션을 기획 / 구현 / 마감 셋으로 나누자고 제안한다.
- ⑦은 하네스를 손댄 운행에만 있다. 프로젝트 쪽 교훈은 프로젝트 `INCIDENTS.md`에, 하네스 쪽 교훈은 하네스 `INCIDENTS.md`에 적는다.
- "검토"와 "검증"이 세 번 나온다 — ③ 기획 문서 독립 검토(독립 에이전트), ⑤ 통합 테스트(tester), ⑦ 릴리스 교차검증(다른 PM 세션).
  대상과 주체가 전부 다르고 서로 대신하지 못한다.

각 단계에서 PM이 실제로 무엇을 하는지는 아래 상세 흐름에 있다.

### 2-2. 역할

| 자리 | 하는 일 | 하지 않는 일 |
|---|---|---|
| **PM** (사용자 대화 세션) | 에이전트 선택·호출, 사용자 결정 수집, 인터페이스 계약 작성, 사고 대기열 기록, 완료 보고 | 소스 코드 직접 작성, 빌드·테스트 직접 실행, 큰 파일 통째로 읽기 |
| spec-writer | 자연어 요구 → `SPEC.md` (기능별 요구사항·수용 기준·미확정 사항). 규모가 크면 먼저 PRD 모드로 `PRD.md` | 모호한 요구를 추측해 확정 |
| tech-spec-writer | 기존 코드·외부 문서를 읽고 `TECH_SPEC.md` (설계, 소유권 맵·계약 초안) | 기능 범위 결정, 코드 수정·실행 |
| implementer | 기능별로 자기 스크래치 디렉터리 안에서 구현(화면 목업도 이 정의로 부른다) | 공유 경로에 직접 쓰기 |
| plan-reviewer | 기획 문서 독립 검토, 보고만 | 파일 수정, 개정 결정 |
| team-lead | 구현물 조립·통합, 체크포인트 커밋, 병합 품질 체크리스트, **PM이 전달한** tester 판정으로 SPEC 체크 | 스스로 완료 판정, tester 호출, 스펙 밖 기능 추가 |
| tester | 수용 기준별 테스트 작성·실행, pass/fail과 원인 보고 (Tier 1 기본, 독립 검증 모드 선택) | 로직 버그 수정 |
| doc-writer | 정리된 내용을 사용자용 문서로 포맷팅 | 스스로 조사 |
| agent-builder | PM 스펙으로 새 에이전트 정의 파일 작성 | 역할 스스로 결정 |
| incidents-summarizer | 열린 사고와 지난 릴리스 뒤 커밋 메시지를 묶어 센 표 작성 | 원인 판단, 규칙 제안, 사고 기록 수정 |

**모든 호출은 PM에서 나간다.** 에이전트가 에이전트를 부르는 구조는 전제하지 않는다(중첩 호출의
포그라운드 대기가 보장되지 않아서). 에이전트가 다른 에이전트의 결과가 필요하면 PM이 연달아 호출해 전달한다.

### 2-3. 상세 흐름 — PM 기준

```text
사용자 설명
  │
  ├─(규모 크거나 목표가 불명확하면) spec-writer [PRD 모드] ──▶ PRD.md
  ▼
① spec-writer ──▶ SPEC.md            PM이 미확정 사항을 사용자에게 "한 번에 하나씩" 확인
  │
  ├─(기존 코드·외부 프로토콜 이해가 핵심이면) tech-spec-writer ──▶ TECH_SPEC.md
  ├─(화면이 걸린 결정이 열려 있으면) 목업 먼저 (ui-mockup 스킬) — 방향이 정해진 뒤에 문서 개정·검토
  ▼
② 기획 문서 독립 검토 (트리거 충족 시, plan-review 스킬)   ·   세션 분리 판단
  ▼
③ 구현 디스패치 (dispatch-implementer 스킬)   기능별 에이전트, 각자 .scratch/<이름>/ 안에서
  ▼
④ team-lead 통합 ──▶ checkpoint-commit.sh ──▶ "검증 준비됨" + 기능 그룹 보고
  ▼
⑤ tester (PM이 그룹별로 호출) ──▶ 판정 ──▶ PM이 team-lead에 전달 ──▶ SPEC 체크 / 재작업
  ▼                                        (같은 기능 3회 연속 실패 = 3-strikes, 사용자에게 보고)
⑥ doc-writer ──▶ 사용자용 README/사용법
  ▼
⑦ PM 종료 체크리스트 ──▶ pre-push-check 스킬 ──▶ 의미있는 커밋·태그·푸시는 사용자 승인 후
```

단계별 요점:

1. **스펙** — `SPEC.md`는 spec-writer만 쓴다(파일 소유권: 한 파일 = 한 소유자). 미확정 사항은 PM이
   사용자에게 하나씩 묻고, **무응답은 동의가 아니다.** 확정된 결정은 같은 턴에
   소유 에이전트에게 문서 개정을 지시한다(이유 한 줄까지). 사용자가 PM 추천과 다르게 정하면 버린 추천안을 이유 줄의 "버린 대안"에 적는다.
2. **독립 검토** — 기능 10개 이상, 수용 기준 100개 이상, SPEC 개정 2회 이상, 또는 확정된 결정 중
   아직 문서에 반영되지 않은 것이 있으면 맥락 없는 독립 에이전트가 PRD·SPEC·TECH_SPEC을 교차 점검한다. 2라운드가 상한.
3. **구현 디스패치** — PM이 각 구현자에게 배타적 경로, 스크래치 디렉터리, 인터페이스 계약(시그니처·필드명·
   공통 규칙의 단일 소유자), `SPEC.md`, 기준선(baseline-handoff 스킬)을 함께 준다. 코드 규칙은 정의가 싣는다.
   구현자는 파일 단위 변경 요약으로 보고한다.
4. **통합** — team-lead가 소유권 맵대로 스크래치에서 최종 경로로 조립하고 체크포인트 커밋을 남긴다.
   동작이 다른 중복 로직은 고르지 않고 PM에게 올린다.
5. **검증** — tester 호출 단위는 기능 6개 이하의 그룹. PM이 매 호출에 `model`과 tier를 넘긴다. 구현자의 "됐다"는 검증이 아니다. 위험도가 높으면 독립 검증 모드(team-lead 맥락 차단)를 켠다.
6. **마감** — `git status`와 시크릿 스캔, `.scratch/`·빌드 사본이 디스크에 남지 않았는지, 검증이 닿지 않은
   영역(브라우저·외부 서비스)의 수동 체크리스트, "완료"의 의미를 보고에 명시한다.

### 2-4. 매 세션 시작 때 확인할 것

- 세션 맨 앞에 "하네스 훅 경고"나 "하네스 경고"(플러그인 미설치)가 있으면 그것부터 해결한다.
- Agent 도구의 `subagent_type` 목록에 정의한 이름(`spec-writer`, `team-lead` …)이 보이는지 본다. `general-purpose`와 `claude`는 설정이 막으므로 쓰지 않는다. 이름이 안 보이면 세션을 다시 열고, 그래도 안 보이면 사용자에게 알린다.
- Agent 도구에 `run_in_background` 파라미터가 있는지 본다. 없으면 포그라운드를 요청할 수 없는 세션이다.
- 현재 세션 모델이 PM 기준(fable/opus)에 맞는지 본다. 아니면 사용자에게 알린다.

### 2-5. 승인 게이트와 커밋 이원화

| 동작 | 설정 | 의미 |
|---|---|---|
| `git commit`, `git tag`, `git push`, `git reset`, `git rm`, `git clean`, `rm -rf`, `npm install` 등 | `ask` | 매번 사용자 승인. "PM도 임의로 커밋하지 않는다"의 기술적 구현 |
| `git push --force`, `.env`·`env.js` 읽기 | `deny` | 차단 |
| 이름 없는 하위 에이전트 호출(`Agent(general-purpose)`·`Agent(claude)`) | `deny` | `CLAUDE.md`를 받는 범용 에이전트로 일하지 못하게 막는다. 정의가 있는 에이전트만 부른다 |
| `scripts/checkpoint-commit.sh` | `allow` | 승인 없이 실행(trust 수락 후). 통합 직후 롤백 지점 전용 — 의미있는 커밋은 여기 쓰지 않는다 |
| `.claude/md-allowlist.txt`(`Edit(**/md-allowlist.txt)`) | `ask` | 새 문서 종류의 등록은 사용자가 알도록 승인을 거친다 |
| `HANDOFF.md` 읽기(`Read(HANDOFF.md)`) | `ask` | 인수인계를 사용자 모르게 읽지 않게 한다. 쪽지가 있다는 알림은 세션 시작 훅이 주고, 읽기는 이 승인 하나로 모은다. 셸·PowerShell 명령으로 내용을 보는 경우와 `scripts/handoff.py clear`(본문을 비움)는 `guard` 훅이 같은 승인으로 넘긴다 |
| `CLAUDE.md`·`HANDOFF.md`·`.claude/settings.json`·`.claude/hook-messages.md`·`.claude/agents/**`·`.claude/skills/**`·`scripts/harness-hook.py`·`scripts/harness_hook/**`의 편집(`Edit(…)`) | `ask` | 편집 도구(`Edit`·`Write`)로 고치면 승인 창이 뜬다. 셸로 쓰는 길은 `guard` 훅이 막는다. 승인 창이 뜨지 않는 실행(`-p`)에서는 거부된다 |

### 2-6. 훅 — 언제 무엇을 하는가

`.claude/settings.json`이 `scripts/harness-hook.py`의 모드 여섯 개를 연결한다. 훅 내부 오류는 작업을 막지 않는다(exit 0).
차단하는 훅의 문구가 곧 규칙이라 지시 문서에 옮겨 적지 않는다 — 정확한 동작은 `scripts/harness-hook.py` 머리 주석과 훅 메시지가 원본이다.
훅이 내보내는 문구는 `.claude/hook-messages.md`에 모여 있다 — `## 이름` 절 하나가 문구 하나이고, 절 제목 아래 `> ` 한 줄은 "언제 나오는가" 설명(모델에게는 가지 않는다)이며, `{이름}` 꼴은 훅이 채우는 빈칸이다. 문구를 바꾸려면 이 파일을 고친다(코드는 이름으로 찾기만 한다). 파일이나 이름이 없거나 빈칸 채우기가 실패해도 막는 판정은 그대로이고 문구만 짧은 기본 문구로 나온다. 파일이 없으면 세션 시작 때 `selfcheck`가 알린다. `python scripts/lint-harness.py`가 코드가 쓰는 이름과 파일의 이름이 맞는지 검사한다.

| 언제 | 훅 | 하는 일 |
|---|---|---|
| 세션 시작 | `selfcheck` | `settings.json`에 훅 연결이 빠졌거나, `permissions.deny`에 에이전트 거부 규칙 두 줄(`Agent(general-purpose)`·`Agent(claude)`)이 없거나, python·훅 스크립트를 실행하지 못하거나, 하네스 플러그인(`open-items`)이 이 프로젝트의 설정에서 켜져 있지 않으면 문제마다 한 줄로 알린다. 인수인계 쪽지(`HANDOFF.md`)가 있으면 한 줄로 알린다(작성 시각, 쓴 세션, 그 뒤 쌓인 커밋 수). 본문은 넣지 않는다(쪽지를 쓴 세션이 `resume`·`compact`로 이어지는 중이면 알리지 않는다). 작성 시각 없음·옛 형식이면 상태마다 한 줄, 24줄을 넘으면 한 줄 더 알린다. 열린 사고가 있으면 건수와 항목을 한 줄씩 알린다(없으면 조용). 정상이면 아무것도 출력하지 않는다 |
| 파일 쓰기 전(`Edit`·`Write`) | `md-guard` | 등록되지 않은 위치에 **새** md를 만들려 하면 멈추고 수정·생성·생략 중 고르게 한다. 이미 있는 파일의 수정은 막지 않는다 |
| 파일 쓰기 전(`Edit`·`Write`) | `secret-guard` | 시크릿 파일 이름(`.env`·`.env.*`(`.example`·`.sample`·`.template` 류 제외), `*.pem`, `*.key`, `id_rsa` 류(`.pub` 제외), `credentials.json`, `*.p12`, `*.pfx`)에 쓰거나, 쓰는 내용에 접두사가 정해진 키 값(AWS·GitHub·Anthropic·OpenAI 류·Slack·Google 키, 개인 키 블록)이 있으면 차단한다. 시크릿 이름(`password`·`token`·`api_key` 류)에 20자 이상 무작위처럼 보이는 값이 붙은 줄은 막지 않고 모델에게 사실 한 줄을 알린다. 예외 목록은 없고, 테스트의 가짜 값은 실행 때 문자열을 이어 붙여 만든다. 차단 기록(`logs/guard-blocks.tsv`)에는 값도 명령도 아닌 경로와 종류만 남는다 |
| 에이전트 호출 전(`Agent`) | `dispatch-check` | 첫 줄이 `[구현 디스패치]`인 지시서에 `dispatch-implementer` 스킬의 여덟 블록 제목이 빠졌으면 멈춘다 |
| 읽기·검색·셸 호출 전(`Read`·`Grep`·`Glob`·`Bash`·`PowerShell`) | `guard` | 하위 에이전트의 `INCIDENTS.md` 접근과 `scripts/handoff.py` 실행, 옛 `RUN_LOG.md` 읽기(PM 포함), PM이 `HANDOFF.md`의 내용을 보는 호출과 `handoff.py clear`를 실행하는 호출(차단이 아니라 사용자 승인으로 넘긴다), 지시 문서나 훅 코드를 쓰는 셸 명령(`>`·`>>`, `tee`, `sed -i`, `cp`·`mv` 등)과 인라인 스크립트(`python -c`, `cmd /c` 등), 지시 문서나 훅 코드를 지우는 명령(`rm`·`git rm`·`Remove-Item` 등. 차단이 아니라 사용자 승인으로 넘긴다), PowerShell 도구에서 지시 문서나 훅 코드의 이름이 든 명령 가운데 읽기가 아닌 것, 시크릿 파일의 내용을 보거나 넘기거나 쓰는 호출(`Read`·경로를 지정한 `Grep`·셸·PowerShell. PM과 하위 에이전트 모두), 커밋(`git commit`, `git add … && git commit`, `-a`, `scripts/checkpoint-commit.sh`) 때 커밋에 들어갈 내용(최대 2MB)에서 찾은 시크릿 파일 이름과 키 값, 같은 호출이 2회 연속 실패한 뒤의 세 번째 시도를 차단한다 |
| 읽기·검색·셸(`Bash`·`PowerShell`) 호출이 실패한 직후 | `tool-failure` | 같은 호출이 2회 연속 실패하면 알리고 `logs/tool-failures.tsv`에 적는다 |

하네스 저장소에서는 `python scripts/test-harness-hook.py`, `python scripts/test-incidents.py`, `python scripts/test-split-doc.py`, `python scripts/test-handoff.py`로 네 스크립트를,
`python scripts/lint-harness.py`로 지시 문서를 점검한다(테스트 스크립트는 설치본에 복사되지 않는다).
훅 테스트는 묶음으로 나뉘어 있다. `--list`로 묶음 이름을 보고, 이름이나 `-k 글자`로 골라 돌리고, `-j 4`를 주면 묶음을 나란히 돌린다(일부 묶음만 돌리면 끝줄이 "부분 실행: …"으로 나와 전체 통과와 구분된다).

### 2-7. 스킬 (필요할 때만 로드)

| 스킬 | 언제 |
|---|---|
| `dispatch-implementer` | 구현·수정·테스트 작성을 에이전트에 맡길 때의 프롬프트 골격 |
| `baseline-handoff` | "정상인데 결함으로 보이기 쉬운 것"을 에이전트에 넘길 때 |
| `coding-guide` | 만들어지는 코드의 규칙. implementer·team-lead·tester의 정의가 `skills:`로 시작 때 싣는다 |
| `plan-review` | SPEC·TECH_SPEC 확정 직후 독립 검토 절차 |
| `ui-mockup` | 화면 배치·모양·메뉴 구성처럼 눈으로 보고 정할 안건을 정적 HTML 목업으로 먼저 보일 때 |
| `tester-round` | PM이 tester를 호출하는 단계 — tier, 호출 단위, 독립 검증 모드 |
| `incidents` | 사고 대기열에 적고, 횟수를 올리고, 장치로 옮긴 뒤 지울 때 |
| `incidents-summary` | 사고 정리 표의 양식과 주의사항 |
| `pre-push-check` | 푸시·의미있는 커밋 전 시크릿·산출물·원격 상태 점검 |
| `project-docs` | 프로젝트 문서의 이름·위치·소유자, 기획 문서를 폴더로 나누는 기준, PRD 단계를 거칠지의 판단 |
| `spec-writing` | 기획 문서에 결정의 이유 한 줄·알려진 한계·참조 링크를 적는 양식 |
| `pm-session` | 세션을 나눌지의 판단, 끊기 전 점검, 새 세션의 시작 순서, 완료 보고 전 종료 점검 |
| `handoff-writing` | 사용자가 인수인계를 요청했을 때 `HANDOFF.md` 쪽지를 쓰는 양식과 반영하는 법 |
| `release-review` | 하네스 자체의 변경을 다른 PM 세션이 공식 문서 기준으로 검증하는 릴리스 교차검증 |
| `claude-code-facts` | Claude Code 동작에 대한 실측·공식 문서 확인 기록 |

## 더 읽을 것

| 문서 | 내용 |
|---|---|
| `CLAUDE.md` | PM이 매번 지킬 판단 규칙 — 호출 구조, 모델 지정, PM 행동 규칙, 루프 방지, 검증, 디스패치 원칙, 세션 운영. 절차는 `.claude/skills/`에 있다 (자동 로드) |
| `HANDOFF.md` | 사용자가 인수인계를 요청할 때 PM이 쓰는 쪽지. 하네스 저장소에는 빈 양식만 있다 |
| `INCIDENTS.md` | 하네스 자체에서 아직 장치로 옮기지 못한 실수의 대기열 (프로젝트 쪽 `INCIDENTS.md`와 별개) |
| `INCIDENTS_SUMMARY.md` | 하네스 검토 때 `incidents-summarizer`가 덮어쓰는 사고 정리 표 |
| `RUN_LOG.md` | 2026-11-21 이전의 실행 기록. 더 쓰지 않고, 훅이 읽기를 막는다 |
| `DESIGN_NOTES.md` | 확정되지 않은 차기 설계 백로그 |
| `reviews/` | 릴리스 교차검증 기록 |
| `plugins/open-items/README.md` | 플러그인의 동작과 한계 |
