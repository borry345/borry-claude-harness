#!/bin/sh
# 하네스를 대상 프로젝트 루트에 설치(복사)한다.
#
# 왜 필요한가: 하네스는 프로젝트 루트에 있어야 (1) CLAUDE.md가 자동 로드되고,
# (2) .claude/settings.json의 git 승인 게이트가 활성화되고, (3) 체크포인트 스크립트가 존재한다.
# 하네스 폴더를 옆에 두고 다른 폴더에서 작업하면 이 셋이 전부 꺼진다(PJT4에서 실제로 발생).
#
# 사용법:
#   sh <하네스 폴더>/scripts/install-into-project.sh <프로젝트 루트> [--force] [--no-plugins]
#
# - 이미 있는 파일은 덮어쓰지 않고 건너뛴다(--force를 주면 덮어씀).
# - HANDOFF.md(인수인계 쪽지)는 --force를 줘도 이미 있으면 덮어쓰지 않는다. 프로젝트의 상태이기 때문이다.
# - 프로젝트 전용 파일(INCIDENTS.md, SPEC.md 등)과 하네스 자체 이력(INCIDENTS.md, INCIDENTS_SUMMARY.md, RUN_LOG.md, .git)은 복사하지 않는다.
# - .claude/settings.json은 사용자가 이미 자기 설정을 갖고 있을 수 있으므로 --force 없이는 절대 덮어쓰지 않는다.
# - plugins/(open-items)는 복사하지 않는다. open-items는 끝에서 `claude plugin install ... --scope local`로
#   이 프로젝트에만 켠다(대상의 .claude/settings.local.json에 기록 — 커밋되지 않고 settings.json은 건드리지 않는다).
#   claude가 없거나 마켓플레이스가 등록돼 있지 않거나 명령이 실패하면 설치기는 실패하지 않고 직접 할 명령을 출력한다.
#   --no-plugins 또는 환경변수 HARNESS_NO_PLUGINS=1이면 이 단계를 건너뛴다.
# - .rgignore(Grep 도구의 검색 제외 파일)는 대상에 있으면 덮어쓰지 않고 HANDOFF.md 줄이 없을 때만 덧붙인다.
# - 대상의 .gitignore는 비밀정보 묶음(하네스 .gitignore의 "# 비밀정보" 아래 빈 줄 전까지) 가운데 없는 줄만 끝에 덧붙인다. 기존 줄은 건드리지 않고 --force로도 덮어쓰지 않는다.
#   .gitignore가 없으면 그 묶음만 담아 새로 만든다. .scratch/, OPEN_ITEMS/, logs/ 줄이 없으면 알리기만 한다.

set -e

FORCE=0
NO_PLUGINS=0
[ -n "$HARNESS_NO_PLUGINS" ] && NO_PLUGINS=1
TARGET=""
for arg in "$@"; do
  case "$arg" in
    --force) FORCE=1 ;;
    --no-plugins) NO_PLUGINS=1 ;;
    -*) echo "알 수 없는 옵션: $arg" >&2; exit 2 ;;
    *) TARGET="$arg" ;;
  esac
done

if [ -z "$TARGET" ]; then
  echo "사용법: install-into-project.sh <프로젝트 루트> [--force] [--no-plugins]" >&2
  exit 2
fi

HARNESS=$(cd "$(dirname "$0")/.." && pwd)

if [ ! -d "$TARGET" ]; then
  echo "대상 폴더가 없습니다: $TARGET" >&2
  exit 2
fi
TARGET=$(cd "$TARGET" && pwd)

# 하네스 폴더 자신이나 그 내부에 설치하는 실수를 막는다.
case "$TARGET/" in
  "$HARNESS"/*) echo "대상이 하네스 폴더 자신(또는 그 안)입니다: $TARGET" >&2; exit 2 ;;
esac

COPIED=0
SKIPPED=0

# copy_one <하네스 기준 상대경로> — 대상에 이미 있으면 --force 없이는 건너뛴다.
copy_one() {
  rel="$1"
  src="$HARNESS/$rel"
  dst="$TARGET/$rel"
  if [ ! -f "$src" ]; then
    echo "  (원본 없음, 건너뜀) $rel"
    return 0
  fi
  if [ -e "$dst" ] && [ "$FORCE" -ne 1 ]; then
    echo "  건너뜀(이미 있음): $rel"
    SKIPPED=$((SKIPPED + 1))
    return 0
  fi
  mkdir -p "$(dirname "$dst")"
  cp "$src" "$dst"
  echo "  복사: $rel"
  COPIED=$((COPIED + 1))
}

echo "하네스: $HARNESS"
echo "대상  : $TARGET"
[ "$FORCE" -eq 1 ] && echo "모드  : --force (기존 파일 덮어씀)"
echo

# 루트 문서 (CLAUDE.md는 반드시 프로젝트 최상위 루트여야 자동 로드된다)
for f in CLAUDE.md DESIGN_NOTES.md; do
  copy_one "$f"
done
# PM의 규칙은 CLAUDE.md로 옮겼다. 이미 설치된 프로젝트에 옛 ORCHESTRATION.md가 남아 있으면 알린다.
if [ -e "$TARGET/ORCHESTRATION.md" ]; then
  echo "  안내: 옛 ORCHESTRATION.md가 남아 있습니다 — PM의 규칙은 이제 CLAUDE.md에 있으니 직접 지우세요"
fi
# 코드 규칙은 coding-guide 스킬로 옮겼다. 이미 설치된 프로젝트에 옛 CODING_GUIDE.md가 남아 있으면 알린다.
if [ -e "$TARGET/CODING_GUIDE.md" ]; then
  echo "  안내: 옛 CODING_GUIDE.md가 남아 있습니다 — 코드 규칙은 이제 coding-guide 스킬에 있으니 직접 지우세요. CLAUDE.md가 @CODING_GUIDE.md를 가져오고 있으면 그 줄도 지우세요"
fi
# HANDOFF.md는 프로젝트의 쪽지라서 --force로도 덮어쓰지 않는다.
if [ -e "$TARGET/HANDOFF.md" ]; then
  echo "  건너뜀(이미 있음, --force로도 덮어쓰지 않음): HANDOFF.md"
  SKIPPED=$((SKIPPED + 1))
else
  copy_one "HANDOFF.md"
fi

# 에이전트 정의
for f in "$HARNESS"/.claude/agents/*.md; do
  [ -f "$f" ] && copy_one ".claude/agents/$(basename "$f")"
done

# 스킬 (절차. CLAUDE.md와 달리 필요할 때만 로드되므로 반복 절차는 여기에 둔다)
if [ -d "$HARNESS/.claude/skills" ]; then
  for d in "$HARNESS"/.claude/skills/*/; do
    [ -d "$d" ] && [ -f "$d/SKILL.md" ] && copy_one ".claude/skills/$(basename "$d")/SKILL.md"
  done
fi

# 권한 설정(git 승인 게이트) — 사용자의 기존 설정이 있으면 --force 없이는 건드리지 않는다(위 규칙).
copy_one ".claude/settings.json"

# 체크포인트 스크립트
copy_one "scripts/checkpoint-commit.sh"

# 훅 스크립트(md 가드 등) — settings.json의 hooks가 이 경로를 부른다. python이 PATH에 있어야 한다.
# 입구(harness-hook.py)와 부품 폴더(scripts/harness_hook/*.py)는 한 묶음이다. 부품이 없거나 깨지면 세션 시작 때 경고가 뜬다.
for f in "$HARNESS"/scripts/harness_hook/*.py; do
  [ -f "$f" ] && copy_one "scripts/harness_hook/$(basename "$f")"
done
copy_one "scripts/harness-hook.py"
# 훅 문구 — 훅이 모델과 사용자에게 내보내는 말이 여기 있다(없으면 막을 때 이유 대신 짧은 기본 문구만 나오고, 세션 시작 때 알린다).
copy_one ".claude/hook-messages.md"
# 인수인계 쪽지 도우미 — 훅이 상태 판정과 커밋 수 세기를 이 파일에서 불러 쓴다(없으면 세션 시작 때 쪽지 알림이 조용히 꺼진다).
copy_one "scripts/handoff.py"

# 줄바꿈 통일(.gitattributes) — 대상에 이미 있으면 --force 없이는 건드리지 않는다.
copy_one ".gitattributes"

# 검색 제외 파일(.rgignore) — Grep 도구(ripgrep)가 경로 없이 검색할 때 HANDOFF.md 줄이 결과에 나오지 않게 한다.
# 대상에 이미 있으면 --force여도 덮어쓰지 않고, HANDOFF.md 줄이 없을 때만 끝에 덧붙인다.
if [ ! -e "$TARGET/.rgignore" ]; then
  copy_one ".rgignore"
elif tr -d '\r' < "$TARGET/.rgignore" | grep -Eq '^/?HANDOFF\.md[[:space:]]*$'; then
  echo "  그대로 둠(HANDOFF.md 줄이 이미 있음): .rgignore"
else
  [ -n "$(tail -c1 "$TARGET/.rgignore")" ] && printf '\n' >> "$TARGET/.rgignore"
  printf 'HANDOFF.md\n' >> "$TARGET/.rgignore"
  echo "  덧붙임(HANDOFF.md 줄): .rgignore"
  COPIED=$((COPIED + 1))
fi

# 비밀정보 묶음(.gitignore) — 하네스 .gitignore의 "# 비밀정보" 줄 아래, 빈 줄 전까지가 묶음이다(줄 목록은 그 파일 한 곳에서만 관리한다).
# 대상에 .gitignore가 이미 있으면 --force여도 덮어쓰지 않고, 묶음 가운데 없는 줄만 끝에 덧붙인다. 없으면 그 묶음만 담아 새로 만든다.
if [ -f "$HARNESS/.gitignore" ]; then
  SECRET_LINES=$(tr -d '\r' < "$HARNESS/.gitignore" | awk '/^# 비밀정보/ {on=1; next} on && /^[[:space:]]*$/ {exit} on && !/^#/ {print}')
  if [ ! -f "$TARGET/.gitignore" ]; then
    printf '# 비밀정보\n%s\n' "$SECRET_LINES" > "$TARGET/.gitignore"
    echo "  복사: .gitignore"
    COPIED=$((COPIED + 1))
  else
    MISSING_SECRET=""
    ADDED_SECRET=0
    while IFS= read -r line; do
      [ -z "$line" ] && continue
      if ! tr -d '\r' < "$TARGET/.gitignore" | grep -Fxq -- "$line"; then
        if [ "$ADDED_SECRET" -eq 0 ] && [ -n "$(tail -c1 "$TARGET/.gitignore")" ]; then
          printf '\n' >> "$TARGET/.gitignore"
        fi
        printf '%s\n' "$line" >> "$TARGET/.gitignore"
        ADDED_SECRET=$((ADDED_SECRET + 1))
      fi
    done <<EOF_SECRET
$SECRET_LINES
EOF_SECRET
    if [ "$ADDED_SECRET" -gt 0 ]; then
      echo "  덧붙임(비밀정보 줄 ${ADDED_SECRET}개): .gitignore"
      COPIED=$((COPIED + 1))
    else
      echo "  그대로 둠(비밀정보 줄이 이미 있음): .gitignore"
    fi
  fi
fi

# 지시 문서 린트와 INCIDENTS 도구 — 설치한 프로젝트에서도 python scripts/lint-harness.py, python scripts/incidents.py list·add·again·close가 돈다.
copy_one "scripts/lint-harness.py"
copy_one "scripts/incidents.py"
copy_one "scripts/split-doc.py"
if [ -f "$TARGET/scripts/checkpoint-commit.sh" ]; then
  chmod +x "$TARGET/scripts/checkpoint-commit.sh" 2>/dev/null || true
fi

echo
echo "완료: 복사 $COPIED개, 건너뜀 $SKIPPED개"

# 훅은 python으로 돈다. 없으면 md 가드 등이 조용히 꺼지므로 설치 때 알린다.
# (Windows의 스토어 대기용 python.exe는 PATH에 있어도 실행에 실패하므로 실제로 돌려 본다.)
if ! python -c "" >/dev/null 2>&1; then
  echo
  echo "주의: python을 실행하지 못했습니다. .claude/settings.json의 훅(md 가드 등)이 동작하지 않습니다. python을 설치한 뒤 세션을 다시 여세요."
fi
if [ -f "$TARGET/.claude/settings.json" ] && ! grep -q "harness-hook.py" "$TARGET/.claude/settings.json"; then
  echo
  echo "주의: 대상의 .claude/settings.json에 하네스 훅이 없습니다(기존 설정을 덮어쓰지 않았습니다). 하네스의 hooks 블록을 직접 병합하세요."
fi
if [ -f "$TARGET/.claude/settings.json" ] && ! { grep -Fq "Agent(general-purpose)" "$TARGET/.claude/settings.json" && grep -Fq "Agent(claude)" "$TARGET/.claude/settings.json"; }; then
  echo
  echo "주의: 대상의 .claude/settings.json의 permissions.deny에 Agent(general-purpose)·Agent(claude) 거부 규칙이 없습니다(기존 설정을 덮어쓰지 않았습니다). 정의가 없는 범용 에이전트가 CLAUDE.md를 받고 일할 수 있으니 하네스의 deny 두 줄을 직접 병합하세요."
fi

# 줄바꿈은 .gitattributes가 맡는다(훅은 없다). 대상 것이 text=auto를 안 쓰면 알리기만 한다.
if [ -f "$TARGET/.gitattributes" ] && ! tr -d '\r' < "$TARGET/.gitattributes" | grep -Eq '^\*[[:space:]]+text=auto'; then
  echo
  echo "알림: 대상의 .gitattributes에 '* text=auto' 줄이 없습니다(기존 파일을 덮어쓰지 않았습니다). 저장소 안 줄바꿈을 LF로 통일하려면 하네스의 .gitattributes 줄을 직접 병합하세요."
fi

# 사후 점검 안내
if [ ! -d "$TARGET/.git" ]; then
  echo
  echo "주의: 대상이 git 저장소가 아닙니다. scripts/checkpoint-commit.sh와 git 승인 게이트는 git 저장소에서만 의미가 있습니다 (git init 필요)."
fi
if [ -e "$TARGET/.claude/settings.json" ] && [ "$SKIPPED" -gt 0 ]; then
  if ! cmp -s "$HARNESS/.claude/settings.json" "$TARGET/.claude/settings.json"; then
    echo
    echo "주의: 대상의 .claude/settings.json이 하네스 것과 다릅니다. git commit/tag/push/reset, npm install 등의 승인 게이트(permissions.ask)와 지시 문서 편집 승인(Edit(CLAUDE.md) 등 일곱 줄)이 그 파일에 있는지, 옛 permissions.deny에 같은 줄이 남아 있지 않은지 직접 확인하고 필요하면 병합하세요."
  fi
fi
echo
echo "주의: 이 폴더의 workspace trust를 수락해야 permissions.allow(체크포인트 커밋 자동 실행), env 값, 서브에이전트 프런트매터 훅이 적용됩니다. 수락 전에는 체크포인트도 승인 프롬프트가 뜨고 훅은 조용히 건너뛰어집니다 (deny/ask는 즉시 적용)."
# 플러그인은 프로젝트 파일이 아니라 claude 설정에 기록된다. open-items는 이 프로젝트에만 켠다(local 범위:
# 대상의 .claude/settings.local.json — 커밋되지 않는다. project 범위는 claude가 settings.json을 통째로 다시 써서
# 하네스 것과 달라지고 위의 비교 경고가 켜지므로 쓰지 않는다).
# 실패해도 설치기는 실패하지 않는다. (Windows에서는 claude가 읽을 수 있게 경로를 드라이브 형태로 바꿔 보여 준다.)
HARNESS_SHOWN=$(cygpath -w "$HARNESS" 2>/dev/null || echo "$HARNESS")
TARGET_SHOWN=$(cygpath -w "$TARGET" 2>/dev/null || echo "$TARGET")
echo
echo "플러그인(Claude Code 2.1.287 이상)"
if [ "$NO_PLUGINS" -eq 1 ]; then
  echo "  --no-plugins: open-items를 켜지 않았습니다. 이 프로젝트에서 쓰려면 프로젝트 루트에서 직접 실행하세요."
  PLUGIN_STATE=skipped
elif ! command -v claude >/dev/null 2>&1; then
  echo "  claude 명령을 찾지 못했습니다. open-items는 아직 켜지지 않았습니다."
  PLUGIN_STATE=failed
else
  if PLUGIN_OUT=$(cd "$TARGET" && claude plugin install open-items@borry-claude-harness --scope local 2>&1); then
    echo "  open-items: 이 프로젝트에 켰습니다(local 범위, .claude/settings.local.json)."
    PLUGIN_STATE=ok
  else
    echo "  open-items: 켜지 못했습니다. open-items는 아직 켜지지 않았습니다. claude의 출력:"
    printf '%s\n' "$PLUGIN_OUT" | sed 's/^/    /'
    PLUGIN_STATE=failed
  fi
fi
if [ "$PLUGIN_STATE" != "ok" ]; then
  echo "  직접 하려면(마켓플레이스 등록은 컴퓨터에 한 번, 설치는 프로젝트마다):"
  echo "    claude plugin marketplace add \"$HARNESS_SHOWN\"      # 또는 GitHub 저장소: borry345/borry-claude-harness"
  echo "    cd \"$TARGET_SHOWN\""
  echo "    claude plugin install open-items@borry-claude-harness --scope local"
fi

# .gitignore에 있어야 할 줄. 스크립트는 대상의 .gitignore를 고치지 않고 빠진 줄만 알린다.
MISSING_IGNORE=""
for entry in .scratch/ OPEN_ITEMS/ logs/; do
  bare=${entry%/}
  found=0
  if [ -f "$TARGET/.gitignore" ]; then
    for form in "$bare" "$bare/" "/$bare" "/$bare/"; do
      if tr -d '\r' < "$TARGET/.gitignore" | grep -Fxq -- "$form"; then
        found=1
      fi
    done
  fi
  if [ "$found" -eq 0 ]; then
    MISSING_IGNORE="$MISSING_IGNORE $entry"
  fi
done
if [ -n "$MISSING_IGNORE" ]; then
  echo
  echo "알림: 대상의 .gitignore에 아래 줄이 없습니다(.scratch/ = 에이전트의 임시 작업 폴더, OPEN_ITEMS/ = open-items의 세션별 진행 상태, logs/ = 훅이 쓰는 실패·차단 기록). 아래 줄은 스크립트가 넣지 않으니 .gitignore에 직접 추가하세요:"
  for entry in $MISSING_IGNORE; do
    echo "  $entry"
  done
fi
echo
echo "다음 단계(PM): 프로젝트 루트에 이 프로젝트 전용 SPEC.md(필요시 PRD.md/TECH_SPEC.md)를 만든다. INCIDENTS.md는 첫 사고를 적을 때 incidents.py add가 만든다. 하네스 문서는 프로젝트 내용을 담지 않는다."
