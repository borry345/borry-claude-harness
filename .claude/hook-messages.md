# 훅 문구

하네스 훅(`scripts/harness-hook.py`)이 모델과 사용자에게 내보내는 문구다. 훅은 이 파일에서 이름으로 찾아 그대로 내보낸다. `{이름}` 꼴은 훅이 채우는 빈칸이다. 절 제목(이름)은 코드와 짝이므로 바꾸지 않는다.

## doc-guard
> 등록되지 않은 위치에 새 md를 만들려 할 때 (md-guard). 빈칸: 만들려는 경로, 등록 파일 경로, 아래 역할 목록

md 가드: 등록되지 않은 위치에 새 md 파일을 만들려고 했습니다: {rel}
만들기 전에 셋 중 하나를 고르세요.
 1) 수정 — 이 내용의 역할을 이미 맡은 문서가 있으면 그 문서를 고칩니다(새 파일을 만들지 않습니다).
 2) 생성 — 어느 기존 문서도 맡지 않은 새 역할이고 다음 세션에도 읽힐 문서라면, {allowlist}에
    "경로  # 이 문서의 역할 한 줄"을 추가한 뒤 다시 만듭니다. 역할을 한 줄로 쓸 수 없으면 1)이나 3)입니다.
 3) 생략 — 이번 작업에서만 쓰는 계획·체크리스트는 파일로 만들지 않고 open_items의 계획으로 올립니다. 그 밖의 임시 파일은 .scratch/ 아래에 둡니다.
하위 에이전트라면 직접 등록하지 말고, 무엇을 왜 만들려 했는지 PM에게 보고하세요.
등록 파일의 수정은 사용자 승인을 거칩니다.

지금 있는 문서와 역할 — 1)에 해당하는지 여기서 먼저 찾으세요:
{roles}

## doc-guard-row
> doc-guard의 역할 목록에서 문서·폴더·등록 항목 하나를 적는 줄의 틀

  {name} — {role}

## doc-guard-row-norole
> 등록 파일의 항목에 역할(# 뒤 글)이 없을 때 doc-guard-row의 {role} 자리에 들어가는 말

(역할이 적혀 있지 않음)

## doc-guard-none
> doc-guard의 역할 목록이 비었을 때 목록 자리에 들어가는 줄

  (아직 없음)

## dispatch-missing
> [구현 디스패치] 지시서에 여덟 블록 중 제목이 빠진 것이 있을 때 (dispatch-check). 빈칸: 빠진 블록 이름들

디스패치 검사: 구현 지시서에 다음 블록의 제목(## …)이 없습니다: {missing}
dispatch-implementer 스킬의 여덟 블록을 전부 넣으세요. 해당이 없는 블록도 제목은 두고 '해당 없음 — 이유'를 적습니다.

## repeat-main
> 같은 호출이 두 번 연속 실패한 뒤 PM이 세 번째를 시도할 때 막는 문구(guard), 두 번째 실패 직후 알리는 문구(tool-failure)

같은 호출이 2회 연속 실패했습니다 — 다시 시도하지 말고 원인을 사용자에게 보고하세요

## repeat-sub
> repeat-main과 같은 상황에서 하위 에이전트에게 가는 문구

같은 호출이 2회 연속 실패했습니다 — 다시 시도하거나 명령을 바꿔 우회하지 말고, 두 실패의 출력을 근거로 BLOCKED로 보고하세요

## incidents
> 하위 에이전트가 INCIDENTS.md를 읽으려 할 때 (guard, 규칙 incidents)

INCIDENTS.md는 PM 전용입니다 — 필요한 내용은 PM에게 요청하세요

## old-log
> 누구든 옛 RUN_LOG.md의 내용을 보려 할 때 (guard, 규칙 old-log)

RUN_LOG.md는 2026-11-21 이전의 실행 기록이라 읽지 않습니다 — 사고는 INCIDENTS.md, 결정은 기획 문서(하네스 자체는 커밋 메시지)를 보세요
옛 항목이 꼭 필요하면 사용자에게 그 부분을 요청하세요

## incidents-direct
> PM이 INCIDENTS.md를 직접 열거나 내용을 출력하려 할 때 (guard, 규칙 incidents-direct)

INCIDENTS.md는 직접 열지 않습니다 — python scripts/incidents.py list(전문은 list --full)로 보고, add·again·close로 고칩니다

## incidents-write
> 하위 에이전트가 scripts/incidents.py로 사고 기록을 고치려 할 때 (guard, 규칙 incidents-write)

사고 기록은 PM만 고칩니다 — 필요한 내용은 보고에 적어 PM에게 요청하세요

## pm-doc
> 하위 에이전트가 PM 전용 문서(HANDOFF.md)를 읽거나 scripts/handoff.py를 돌리려 할 때 (guard, 규칙 pm-doc)

이 문서는 PM용이라 하위 에이전트는 읽지 않습니다 — 호출한 쪽의 지시와 자기 정의 파일을 따르세요
꼭 필요한 내용이 있으면 보고에 적어 PM에게 요청하세요

## handoff-ask
> PM(주 세션)의 호출이 HANDOFF.md의 내용을 보여 줄 때 (guard, 규칙 handoff-ask). 승인 창에 사용자에게도 보이고, 승인 창이 없는 실행(-p)에서는 거부되어 모델에게 간다

이 호출은 HANDOFF.md(인수인계 쪽지)의 내용을 보여 줍니다. 쪽지는 사용자가 읽기를 승인한 세션만 읽습니다. 승인 창이 없는 실행(-p)에서는 거부됩니다. 읽을지는 사용자가 정합니다.

## handoff-clear-ask
> PM(주 세션)이 scripts/handoff.py clear를 실행하려 할 때 (guard, 규칙 handoff-clear-ask). 승인 창에 사용자에게도 보이고, 승인 창이 없는 실행(-p)에서는 거부되어 모델에게 간다

이 호출은 HANDOFF.md(인수인계 쪽지)의 본문을 비웁니다. 승인 창이 없는 실행(-p)에서는 거부됩니다. 비울지는 사용자가 정합니다.

## protected-delete-ask
> 셸 명령으로 지시 문서나 훅 코드를 지우려 할 때 (guard, 규칙 protected-delete-ask). 승인 창에 사용자에게도 보이고, 승인 창이 없는 실행(-p)에서는 거부되어 모델에게 간다. 빈칸: 경로

이 호출은 지시 문서나 훅 코드({path})를 지웁니다. 승인 창이 없는 실행(-p)에서는 거부됩니다. 지울지는 사용자가 정합니다.

## protected-write
> 셸이나 스크립트로 지시 문서(CLAUDE.md 등, .claude/settings.json·agents·skills, .claude/hook-messages.md)나 훅 코드(scripts/harness-hook.py, scripts/harness_hook/)를 고치려 할 때 (guard, 규칙 protected-write)

지시 문서와 훅 코드는 셸이나 스크립트로 고칠 수 없습니다 — Edit·Write 도구로 고치세요(사용자 승인 창이 뜹니다)

## protected-powershell
> PowerShell 도구의 명령에 지시 문서나 훅 코드의 이름이 있고 읽기 명령이 아닐 때 (guard, 규칙 protected-powershell)

PowerShell 도구에서는 지시 문서나 훅 코드의 이름이 든 명령 가운데 읽기 명령만 통과합니다 — 고칠 때는 Edit·Write 도구를 쓰세요(사용자 승인 창이 뜹니다)

## secret-read
> 시크릿 파일(.env, .env.*, *.pem, *.key, id_rsa 류, credentials.json, *.p12, *.pfx)의 내용을 보여 주거나 다른 곳으로 넘기는 호출 (guard, 규칙 secret-read). 예시 파일(.env.example 등)과 .pub는 해당 없음. 빈칸: 경로

시크릿 가드: 시크릿 파일 이름({path})이라 이 호출을 막았습니다. 시크릿 파일은 내용을 읽지 않습니다.
값이 필요한 작업이면 어떤 설정이 왜 필요한지를 보고에 적어 사용자가 직접 채우게 합니다. 이름만 담은 예시 파일(.env.example)은 읽을 수 있습니다.

## secret-file-write
> 시크릿 파일 이름의 파일에 Edit·Write나 셸로 쓰려 할 때 (secret-guard와 guard, 규칙 secret-file-write). 빈칸: 경로

시크릿 가드: 시크릿 파일 이름({path})이라 쓰기를 막았습니다. 시크릿 파일은 사용자가 직접 만들고 채웁니다.
필요한 설정의 이름만 담은 예시 파일(.env.example)은 쓸 수 있습니다. 어떤 값이 필요한지는 보고에 적습니다.

## secret-write
> Edit·Write로 쓰는 내용에 접두사가 정해진 키 값이 있을 때 (secret-guard, 규칙 secret-write). 값은 싣지 않는다. 빈칸: 경로, 줄 번호(쓰는 내용 기준), 종류

시크릿 가드: {rel}에 쓰려는 내용의 {line}째 줄에 {kind} 형식의 값이 있어 쓰기를 막았습니다. 값은 문구와 기록에 싣지 않았습니다.
키 값은 파일에 적지 않고 저장소 밖의 설정이나 환경 변수에서 읽습니다. 테스트나 문서의 가짜 값은 코드에서 문자열을 이어 붙여 실행 때 만듭니다.
하위 에이전트라면 값을 적지 말고 무엇이 필요한지 보고에 적으세요.

## secret-commit
> 커밋에 들어갈 내용에 시크릿 파일 이름이나 접두사가 정해진 키 값이 있을 때 (guard, 규칙 secret-commit). 값은 싣지 않는다. 빈칸: 걸린 목록(secret-commit-row 줄들)

시크릿 가드: 커밋에 들어갈 내용에서 다음이 걸려 커밋을 막았습니다.
{hits}
값은 문구와 기록에 싣지 않았습니다. 파일이면 .gitignore에 넣고 git rm --cached로 스테이징에서 뺍니다. 값이면 코드에서 지우고 저장소 밖의 설정에서 읽도록 바꾼 뒤 다시 커밋합니다.
이미 원격에 올라간 값이면 폐기하고 새로 발급받아야 하니 사용자에게 알립니다.

## secret-add
> 커밋 없이 git add -f만 있는 호출에서 스테이징에 넣으려는 경로에 시크릿 파일 이름이나 접두사가 정해진 키 값이 있을 때 (guard, 규칙 secret-commit). 값은 싣지 않는다. 빈칸: 걸린 목록(secret-commit-row 줄들)

시크릿 가드: 스테이징에 넣으려는 경로에서 다음이 걸려 막았습니다.
{hits}
값은 문구와 기록에 싣지 않았습니다. 이 호출은 실행되지 않아 스테이징은 그대로입니다.

## secret-commit-row
> secret-commit의 걸린 목록에서 한 건을 적는 줄의 틀. 빈칸: 경로(와 줄 번호), 종류

  {where} — {kind}

## secret-commit-more
> 걸린 건이 30건을 넘을 때 secret-commit 목록 끝에 덧붙이는 줄. 빈칸: 더 있는 건수

  … 외 {rest}건

## secret-notice
> Edit·Write로 쓰는 내용에 시크릿 이름(password, secret, token, api_key 류)이 붙은 무작위처럼 보이는 값이 있지만 통과시킬 때 (secret-guard, 알림만). 값은 싣지 않는다. 빈칸: 경로, 줄 번호들

시크릿 가드 알림: {rel}에 쓴 내용의 {lines}째 줄에 시크릿 이름이 붙은 20자 이상의 무작위처럼 보이는 값이 있습니다. 쓰기는 통과했고 값은 기록하지 않았습니다. 실제 시크릿이면 파일에서 지우고 저장소 밖의 설정에서 읽도록 바꿉니다.

## secret-notice-limit
> 커밋 검사가 끝까지 돌지 못해 검사 없이 통과시킬 때 (guard, 알림만). 빈칸: 이유(아래 secret-limit-*)

시크릿 가드 알림: 커밋에 들어갈 내용을 검사하지 못했습니다({reason}). 시크릿 검사 없이 통과했습니다.

## secret-limit-size
> secret-notice-limit의 {reason} 자리: 읽는 양 상한을 넘었을 때

읽는 양이 2MB를 넘음

## secret-limit-git
> secret-notice-limit의 {reason} 자리: git이 실패했거나 시간(15초)을 넘었을 때

git 호출이 실패했거나 시간을 넘김

## session-settings-unreadable
> 세션 시작 때 .claude/settings.json을 읽지 못했을 때 (selfcheck). 빈칸: 오류 내용

하네스 훅 경고: .claude/settings.json을 읽지 못했습니다 ({error}). md 가드가 꺼져 있습니다.

## session-hook-missing
> 세션 시작 때 settings.json에 하네스 훅 하나가 연결돼 있지 않을 때 (selfcheck). 빈칸: 이벤트, 훅 모드, 꺼지는 기능 이름(아래 session-label-*)

하네스 훅 경고: .claude/settings.json의 {event}에 {mode} 훅이 없습니다. {label} 기능이 꺼져 있습니다 — 하네스의 settings.json과 병합하면 켜집니다.

## session-label-md-guard
> session-hook-missing의 {label} 자리: md-guard 훅이 없을 때 꺼지는 기능

md 가드

## session-label-secret-guard
> session-hook-missing의 {label} 자리: secret-guard 훅이 없을 때 꺼지는 기능

시크릿 가드(키 값·시크릿 파일 쓰기 차단)

## session-label-dispatch-check
> session-hook-missing의 {label} 자리: dispatch-check 훅이 없을 때 꺼지는 기능

구현 지시서 검사

## session-label-guard
> session-hook-missing의 {label} 자리: guard 훅이 없을 때 꺼지는 기능

INCIDENTS·옛 RUN_LOG·지시 문서·훅 코드 보호, 시크릿 파일 읽기·커밋 검사, 반복 실패 차단

## session-label-tool-failure
> session-hook-missing의 {label} 자리: tool-failure 훅이 없을 때 꺼지는 기능

반복 실패 알림

## session-deny-missing
> 세션 시작 때 settings.json의 deny에 에이전트 거부 규칙이 없을 때 (selfcheck). 빈칸: 규칙

하네스 훅 경고: .claude/settings.json의 permissions.deny에 {rule}이 없습니다. 정의가 없는 범용 에이전트가 CLAUDE.md를 받고 일할 수 있습니다 — 하네스의 settings.json과 병합하면 규칙이 들어갑니다.

## session-plugin-off-required
> 세션 시작 때 꼭 필요한 하네스 플러그인이 이 프로젝트에서 꺼져 있을 때 (selfcheck). 빈칸: 플러그인 이름, 없으면 안 되는 이유, 켜는 명령, 아래 session-plugin-note

하네스 경고: {name} 플러그인이 이 프로젝트 설정에서 켜져 있지 않습니다 — {missing}. 프로젝트 루트에서: {command} ({note})

## session-plugin-off-optional
> 세션 시작 때 선택 플러그인이 꺼져 있을 때 (selfcheck). 지금 선택 플러그인은 없어 나오지 않는다

하네스 안내: {name} 플러그인(선택)은 이 프로젝트 설정에서 켜져 있지 않습니다 — {missing}({note})

## session-plugin-note
> 플러그인 꺼짐 알림 끝에 붙는 말

--plugin-dir로 시작했다면 설정에 흔적이 없어 이 알림은 해당하지 않습니다

## session-plugin-open-items-missing
> open-items 플러그인이 꺼져 있을 때 "없으면 안 되는 이유" 자리에 들어가는 말

진행 상태를 넘길 곳이 없습니다

## session-handoff-note
> 세션 시작 때 인수인계 쪽지가 있을 때의 알림 한 줄 (selfcheck). 본문은 싣지 않는다. 빈칸: 작성 시각, 쓴 세션, 커밋 수 문구(아래 두 절 중 하나)

하네스 안내: 인수인계 쪽지(HANDOFF.md)가 있습니다 — 작성 시각 {written}, 쓴 세션 {session}, {commits}. 본문은 싣지 않았습니다. 읽으려면 Read 도구로 HANDOFF.md를 열고 사용자 승인을 받습니다. 읽은 뒤에는 쓴 세션의 목록을 open_items의 adopt로 이어받을 수 있습니다.

## session-handoff-commits
> session-handoff-note의 {commits} 자리: 커밋 수를 셌을 때. 빈칸: 건수

그 뒤 커밋 {n}건(쪽지를 담은 커밋 포함)

## session-handoff-commits-unknown
> session-handoff-note의 {commits} 자리: 커밋 수를 세지 못했을 때. 빈칸: 이유(아래 두 절 중 하나)

그 뒤 커밋 수는 알 수 없습니다({why})

## session-handoff-why-git
> session-handoff-commits-unknown의 {why} 자리: git을 실행하지 못했거나 이 폴더가 저장소가 아닐 때

git을 쓸 수 없거나 저장소가 아님

## session-handoff-why-base
> session-handoff-commits-unknown의 {why} 자리: 쪽지의 기준 커밋이 없거나, 이 저장소에 없거나, 현재 브랜치의 조상이 아닐 때

쪽지의 기준 커밋이 이 브랜치에 없음(옛 양식, 브랜치 변경, 얕은 복제 포함)

## session-handoff-unstamped
> 인수인계 쪽지에 본문은 있는데 작성 시각이 없을 때 (selfcheck)

하네스 안내: HANDOFF.md에 본문이 있는데 작성 시각이 없습니다 — 사용자에게 알릴 일입니다. 방금 쓴 쪽지라면 python scripts/handoff.py written --session <목록 id> 를 실행합니다.

## session-handoff-old-format
> HANDOFF.md가 옛 형식일 때 (selfcheck)

하네스 안내: HANDOFF.md가 옛 형식입니다(작성 시각·쓴 세션 줄이 없음). `python scripts/handoff.py clear`로 새 양식으로 바꿀 수 있습니다(옛 내용은 지워집니다).

## session-handoff-long
> HANDOFF.md가 권장 줄 수를 넘을 때 (selfcheck). 빈칸: 파일 이름, 줄 수, 권장 줄 수

하네스 안내: {file}가 {count}줄입니다(권장 {max}줄 안쪽). 다음 인수인계 때 통째로 고쳐 쓰고 지난 내용을 지우면 줄어듭니다.

## session-incidents-count
> 세션 시작 때 INCIDENTS.md에 새 양식의 열린 사고가 있을 때 첫 줄 (selfcheck). 빈칸: 건수, session-incidents-again

하네스 안내: 아직 장치로 옮기지 못한 사고가 {count}건 있습니다{again}. 전문: python scripts/incidents.py list --full

## session-incidents-again
> session-incidents-count의 {again} 자리: 2회 이상 반복된 사고가 있을 때. 빈칸: 건수

(2회 이상 {n}건은 옮길 차례)

## session-incidents-row
> 열린 사고 하나를 적는 줄의 틀. 빈칸: 번호, 제목, 횟수

#{num} {title} — {times}회

## session-incidents-more
> 열린 사고가 여덟 건을 넘어 나머지를 줄일 때. 빈칸: 나머지 건수

… 외 {rest}건

## session-incidents-old
> INCIDENTS.md에 옛 양식 항목이 있을 때 (selfcheck). 빈칸: 건수

하네스 안내: INCIDENTS.md에 옛 양식 항목이 {count}건 있습니다. close로 지울 수 있습니다.
