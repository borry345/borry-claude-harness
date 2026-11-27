import { expect, test } from 'claude-code/testing'

import {
  addNodes,
  agentFileName,
  agentIdOfFile,
  agentSummary,
  addReport,
  applyInput,
  isWrite,
  judgeSystem,
  JUDGE_SYSTEM,
  reportLateLine,
  reportMessage,
  reportNote,
  unverifiedItems,
  blockMessage,
  judgePrompt,
  lateLine,
  parseVerdict,
  shouldJudge,
  historyLine,
  isBlank,
  mergeHistoryFile,
  parseHistory,
  isFinalEnd,
  isSessionAgentFile,
  removeExact,
  changesLine,
  GATE_DENY,
  hasOpenStep,
  isGated,
  mirrorAdd,
  mirrorDone,
  mirrorRemove,
  mirrorTodos,
  FOLD_KEY,
  paneLines,
  pathKey,
  pushChange,
  resolveRow,
  setDoneAt,
  bandParts,
  cells,
  current,
  currentText,
  emptyDoc,
  findOwnFile,
  hintLine,
  pickOthers,
  resolveAdopt,
  sessionFileName,
  formatList,
  isEmpty,
  markDone,
  parse,
  progress,
  reminder,
  serialise,
  setPlan,
  summary,
} from '../hooks/store'
import type { Doc } from '../hooks/store'

const OUTLINE = [
  '요리하기',
  '  재료 사기',
  '  도구 준비하기',
  '  레시피 확인하기',
  '컴퓨터로 놀기',
  '마무리 숙제하기',
  '  수학',
  '  영어',
].join('\n')

const base = (): Doc => setPlan(emptyDoc(), OUTLINE)

test('tree round trip in LF and CRLF keeps nested checked state', async () => {
  let d = base()
  d = markDone(d, '1.1 1.2').doc
  d = { ...d, focus: '집안일', decisions: ['A로 갈까요?'], deferred: ['린트'] }
  for (const eol of ['\n', '\r\n'] as const) {
    const text = serialise(d, eol)
    expect(text.startsWith('# 진행 상황')).toBe(true)
    expect(text).toContain(`  - [x] 재료 사기`)
    expect(text).toContain(`- [ ] 요리하기`)
    expect(text.includes('﻿')).toBe(false)
    expect(parse(text)).toEqual(d)
    if (eol === '\r\n') expect(text.split('\r\n').length).toBe(text.split('\n').length)
  }
})

test('parse tolerates tabs, 4-space indents, the old title and hand edits', async () => {
  const text =
    '﻿# 미결 항목\n\n## 지금 하던 일\n* 하던 일\n\n## 계획\n- [x] A\n\t- [x] A1\n\t- [x] A2\n- B\n    - B1\n        - [X] B1a\n    - B2\n\n## 사용자 결정 대기\n- 질문1\n- [x] 끝난 것\n- [ ]   질문2  \n\n## 미룬 일\n'
  const d = parse(text)
  expect(d.focus).toBe('하던 일')
  expect(d.decisions).toEqual(['질문1', '질문2'])
  expect(d.plan[0]?.isDone).toBe(true)
  expect(d.plan[1]?.children[0]?.children[0]?.isDone).toBe(true)
  expect(d.plan[1]?.children[0]?.isDone).toBe(true) // derived from its only child
  expect(d.plan[1]?.isDone).toBe(false)
})

test('a parent is done exactly when its children are; marking a parent marks the subtree', async () => {
  let d = base()
  d = markDone(d, '1.1 1.2 1.3').doc
  expect(d.plan[0]?.isDone).toBe(true)
  d = markDone(base(), '3').doc
  expect(d.plan[2]?.children.every(c => c.isDone)).toBe(true)
  expect(markDone(base(), '9 1.9').errors.length).toBe(2)
  // a child added under a done leaf reopens the parent
  const r = applyInput(markDone(base(), '2').doc, { add: '2: 설거지' })
  expect(r.doc.plan[1]?.isDone).toBe(false)
  expect(r.doc.plan[1]?.children.length).toBe(1)
})

test('progress counts leaves; current is the first undone leaf with its path', async () => {
  let d = base()
  expect(progress(d)).toEqual({ done: 0, total: 6 })
  d = markDone(d, '1.1 1.2').doc
  expect(progress(d)).toEqual({ done: 2, total: 6 })
  expect(current(d)?.id).toBe('1.3')
  expect(currentText(d)).toBe('요리하기 › 레시피 확인하기')
  d = markDone(d, '1 2 3').doc
  expect(current(d)).toBeUndefined()
  expect(isEmpty(d)).toBe(true)
  expect(parse(serialise(d, '\n')).plan.length).toBe(3) // stays in the file
})

test('replacing the plan keeps done state by full path text', async () => {
  let d = markDone(base(), '1.1 2').doc
  const re = setPlan(
    d,
    ['요리하기', '  재료 사기', '  새 단계', '컴퓨터로 놀기', '마무리 숙제하기', '  재료 사기'].join('\n'),
  )
  expect(re.plan[0]?.children[0]?.isDone).toBe(true) // same path
  expect(re.plan[0]?.children[1]?.isDone).toBe(false)
  expect(re.plan[1]?.isDone).toBe(true)
  expect(re.plan[2]?.children[0]?.isDone).toBe(false) // same text, different path
  expect(setPlan(re, '').plan).toEqual([])
})

test('one call can combine fields; the result is one line', async () => {
  const start = { ...base(), decisions: ['첫 질문', '둘째 질문'], deferred: ['나중'] }
  const r = applyInput(start, {
    done: '1.1 1.2',
    ask: '커밋해도 될까요?',
    answered: '1',
    focus: '요리 중',
    defer: '린트',
    undefer: '1',
    add: '1: 설거지',
  })
  expect(r.errors).toEqual([])
  expect(r.doc.focus).toBe('요리 중')
  expect(r.doc.decisions).toEqual(['둘째 질문', '커밋해도 될까요?'])
  expect(r.doc.deferred).toEqual(['린트'])
  expect(r.doc.plan[0]?.children.length).toBe(4)
  const line = summary(r.doc, r.errors)
  expect(line).toBe('진행 2/7 ▸ 1.3 레시피 확인하기 | 결정 2 | 미룸 1')
  expect(line.includes('\n')).toBe(false)
  expect(summary(r.doc, ['done 9번 없음'])).toContain('오류: done 9번 없음')
  expect(applyInput(start, { answered: '7' }).errors.length).toBe(1)
})

test('list shows the indented tree with ids and marks', async () => {
  const text = formatList(markDone(base(), '1').doc)
  expect(text).toContain('1 ✔ 요리하기 (3/3)')
  expect(text).toContain('  1.1 ✔ 재료 사기')
  expect(text).toContain('3 ☐ 마무리 숙제하기 (0/2)')
})

test('reminder is at most 3 lines and empty when nothing is open', async () => {
  expect(reminder(emptyDoc())).toBeNull()
  expect(reminder({ ...emptyDoc(), deferred: ['x'] })).toBeNull()
  const many: Doc = {
    ...markDone(base(), '1.1').doc,
    focus: 'x',
    decisions: Array.from({ length: 30 }, (_, i) => `질문${i}`),
    deferred: ['d'],
  }
  const r = reminder(many) ?? ''
  const rows = r.split('\n')
  expect(rows.length).toBe(3)
  expect(rows[1]).toBe('진행 1/6 ▸ 요리하기 › 도구 준비하기')
  expect(rows[2]).toContain('결정 대기 30건: 질문0 (+29)')
})

test('band shows the current path, shortened to fit, never cutting decisions', async () => {
  const d: Doc = {
    ...markDone(base(), '1.1 1.2').doc,
    focus: '아주 긴 하던 일 설명이 계속 이어집니다 아주 길게',
    decisions: ['q', 'r'],
    deferred: ['d'],
  }
  expect(bandParts(d, 120).plan).toBe('진행 2/6 ▸ 요리하기 › 레시피 확인하기')
  for (const cols of [120, 80, 60, 40, 30]) {
    const b = bandParts(d, cols)
    expect(b.decisions).toBe('결정 대기 2건')
    const total = cells(b.focus + (b.focus && b.plan ? '  ' : '') + b.plan + ' │ ' + b.decisions + (b.deferred ? ' │ ' + b.deferred : ''))
    if (cols >= 60) expect(total).toBeLessThanOrEqual(cols)
  }
  expect(bandParts({ ...emptyDoc(), decisions: ['q'] }, 80)).toEqual({ focus: '', plan: '', decisions: '결정 대기 1건', deferred: '' })
})

const open = (decisions: string[] = [], deferred: string[] = []): Doc => ({ ...emptyDoc(), decisions, deferred })

test('session file name is date plus first 8 id chars, in local time', async () => {
  expect(sessionFileName(new Date(2026, 10, 19, 23, 59), '9f0b4edb-1111-2222-3333-444455556666')).toBe('2026-11-19-9f0b4edb.md')
  expect(sessionFileName(new Date(2026, 0, 5), 'abcdef12')).toBe('2026-01-05-abcdef12.md')
})

test('own file is found by id suffix whatever its date, never an adopted one', async () => {
  const names = ['2026-11-17-9f0b4edb.adopted.md', '2026-11-18-ab12cd34.md', '2026-11-18-9f0b4edb.md']
  expect(findOwnFile(names, '9f0b4edb-xxxx')).toBe('2026-11-18-9f0b4edb.md')
  expect(findOwnFile(names, 'ffffffff-xxxx')).toBeUndefined()
})

test('other lists: open only, no adopted, newest first, max 3, legacy last', async () => {
  const l = (stem: string, doc: Doc) => ({ stem, doc })
  const lists = [
    l('2026-11-16-aaaaaaaa', open(['q'])),
    l('2026-11-18-bbbbbbbb', open(['q'])),
    l('2026-11-17-cccccccc', emptyDoc()),
    l('2026-11-17-dddddddd.adopted', open(['q'])),
    l('2026-11-19-eeeeeeee', open([], ['d'])),
    l('2026-11-15-ffffffff', open(['q'])),
    l('OPEN_ITEMS', open(['q'])),
  ]
  const r = pickOthers(lists)
  expect(r.total).toBe(5)
  expect(r.shown.map(x => x.stem)).toEqual(['2026-11-19-eeeeeeee', '2026-11-18-bbbbbbbb', '2026-11-16-aaaaaaaa'])
  expect(pickOthers([l('OPEN_ITEMS', open(['q']))]).shown[0]?.stem).toBe('OPEN_ITEMS')
})

test('hint line text', async () => {
  expect(hintLine([])).toBeNull()
  expect(hintLine([{ stem: 'x', doc: emptyDoc() }])).toBeNull()
  const d = { ...setPlan(emptyDoc(), 'a\nb\nc'), decisions: ['q'] }
  expect(hintLine([{ stem: '2026-11-18-ab12cd34', doc: markDone(d, '1').doc }])).toBe(
    '이전 목록 1개에 열린 항목이 있습니다: 2026-11-18-ab12cd34 (진행 1/3, 결정 1) — 이어받으려면 adopt',
  )
  expect(hintLine([{ stem: 's', doc: open([], ['d']) }])).toContain('s (미룸 1)')
})

test('adopt target by stem or 8-char id', async () => {
  const stems = ['2026-11-18-ab12cd34', 'OPEN_ITEMS']
  expect(resolveAdopt(stems, 'ab12cd34')).toBe('2026-11-18-ab12cd34')
  expect(resolveAdopt(stems, '2026-11-18-ab12cd34')).toBe('2026-11-18-ab12cd34')
  expect(resolveAdopt(stems, 'OPEN_ITEMS')).toBe('OPEN_ITEMS')
  expect(resolveAdopt(stems, 'zzzz')).toBeUndefined()
  expect(resolveAdopt(stems, '')).toBeUndefined()
})

const lineTexts = (d: Doc, open: Record<string, boolean> = {}) =>
  paneLines(d, 3, open).map(l => `${'  '.repeat(l.depth)}${l.text}`)

test('a toggle overrides the default open state, both ways', async () => {
  // 1.1 done: "요리하기" holds the current step (default open); "마무리 숙제하기" is closed.
  const d = markDone(base(), '1.1').doc
  const def = lineTexts(d)
  expect(def).toContain('  ▸ 도구 준비하기')
  expect(def).not.toContain('  ☐ 수학')
  // open a closed parent that holds no current step
  const opened = lineTexts(d, { [pathKey(['마무리 숙제하기'])]: true })
  expect(opened).toContain('  ☐ 수학')
  // close the parent that holds the current step: its children and the current mark vanish
  const closed = lineTexts(d, { [pathKey(['요리하기'])]: false })
  expect(closed).toContain('☐ 요리하기 (1/3)')
  expect(closed.some(t => t.includes('▸'))).toBe(false)
  // a fully done parent opens too
  const all = markDone(base(), '1').doc
  expect(lineTexts(all)).not.toContain('  ✔ 재료 사기')
  expect(lineTexts(all, { [pathKey(['요리하기'])]: true })).toContain('  ✔ 재료 사기')
  // the key is the whole text path
  const nested = paneLines(d, 3, { [pathKey(['마무리 숙제하기'])]: true }).find(l => l.label === '수학')
  expect(nested?.path).toEqual(['마무리 숙제하기', '수학'])
  // the rows say what a press would flip
  const rows = paneLines(d)
  expect(rows[0]).toMatchObject({ isParent: true, isOpen: true, mark: '☐', path: ['요리하기'] })
  expect(rows.find(l => l.label.startsWith('마무리'))).toMatchObject({ isParent: true, isOpen: false })
})

test('the folded-done row expands to every done step and folds back', async () => {
  const outline = Array.from({ length: 6 }, (_, i) => `단계${i + 1}`).join('\n')
  const d = markDone(setPlan(emptyDoc(), outline), '1 2 3 4 5').doc
  const folded = paneLines(d)
  expect(folded[0]).toMatchObject({ text: '… 완료 2단계', kind: 'collapsed', isOpen: false })
  expect(folded.map(l => l.text)).not.toContain('✔ 단계1')
  const open = paneLines(d, 3, { [FOLD_KEY]: true })
  expect(open[0]).toMatchObject({ text: '… 완료 2단계', isOpen: true })
  expect(open.map(l => l.text)).toEqual(['… 완료 2단계', '✔ 단계1', '✔ 단계2', '✔ 단계3', '✔ 단계4', '✔ 단계5', '▸ 단계6'])
  expect(paneLines(d, 3, { [FOLD_KEY]: false }).map(l => l.text)).toEqual(folded.map(l => l.text))
})

test('the person checks and unchecks a leaf and a parent', async () => {
  const d = base()
  // leaf
  const a = setDoneAt(d, ['요리하기', '재료 사기'], true)
  expect(a.change).toEqual({ kind: 'done', text: '1.1 재료 사기' })
  expect(a.doc.plan[0]?.children[0]?.isDone).toBe(true)
  const b = setDoneAt(a.doc, ['요리하기', '재료 사기'], false)
  expect(b.change).toEqual({ kind: 'undone', text: '1.1 재료 사기' })
  expect(b.doc).toEqual(d)
  // a parent takes every descendant, either way
  const c = setDoneAt(d, ['마무리 숙제하기'], true)
  expect(c.change?.text).toBe('3 마무리 숙제하기')
  expect(c.doc.plan[2]?.children.every(x => x.isDone)).toBe(true)
  const e = setDoneAt(c.doc, ['마무리 숙제하기'], false)
  expect(e.change?.kind).toBe('undone')
  expect(e.doc.plan[2]?.children.some(x => x.isDone)).toBe(false)
  expect(e.doc.plan[2]?.isDone).toBe(false)
  // unchecking one leaf of a done parent reopens the parent but keeps the others
  const f = setDoneAt(markDone(d, '1').doc, ['요리하기', '도구 준비하기'], false)
  expect(f.doc.plan[0]?.isDone).toBe(false)
  expect(f.doc.plan[0]?.children.map(x => x.isDone)).toEqual([true, false, true])
  // already in that state, or a path that is gone: no change
  expect(setDoneAt(d, ['요리하기'], false).change).toBeUndefined()
  expect(setDoneAt(d, ['없는 단계'], true).change).toBeUndefined()
  expect(setDoneAt(d, ['요리하기', '없음'], true).change).toBeUndefined()
  // the file keeps its format
  expect(parse(serialise(c.doc, '\n'))).toEqual(c.doc)
})

test('a press removes a decision or a deferred row, like answered / undefer', async () => {
  const d = { ...base(), decisions: ['A?', 'B?'], deferred: ['린트', '문서'] }
  const r = resolveRow(d, 'decisions', 'A?')
  expect(r.doc.decisions).toEqual(['B?'])
  expect(r.change).toEqual({ kind: 'answered', text: 'A?' })
  const q = resolveRow(d, 'deferred', '문서')
  expect(q.doc.deferred).toEqual(['린트'])
  expect(q.change).toEqual({ kind: 'dropped', text: '문서' })
  expect(applyInput(d, { answered: '1' }).doc.decisions).toEqual(r.doc.decisions)
  expect(applyInput(d, { undefer: '2' }).doc.deferred).toEqual(q.doc.deferred)
  expect(resolveRow(d, 'decisions', '없는 질문').change).toBeUndefined()
})

test('the changes line names each kind, caps names, and an undo cancels the check', async () => {
  expect(changesLine([])).toBeNull()
  let l = pushChange([], { kind: 'done', text: '1.2 레시피 확인하기' })
  expect(changesLine(l)).toBe('사용자가 직접 완료 표시: 1.2 레시피 확인하기')
  l = pushChange(l, { kind: 'undone', text: '1.1 재료 사기' })
  expect(changesLine(l)).toBe('사용자가 직접 완료 표시: 1.2 레시피 확인하기 / 사용자가 완료 해제: 1.1 재료 사기')
  // check then uncheck the same row: nothing to tell
  expect(pushChange(l, { kind: 'undone', text: '1.2 레시피 확인하기' }).map(c => c.text)).toEqual(['1.1 재료 사기'])
  // the same press twice is one name
  expect(pushChange(l, { kind: 'done', text: '1.2 레시피 확인하기' }).length).toBe(2)
  // cap: three names, then (+N)
  const many = ['a', 'b', 'c', 'd', 'e'].reduce((acc, t) => pushChange(acc, { kind: 'done', text: t }), [] as ReturnType<typeof pushChange>)
  expect(changesLine(many)).toBe('사용자가 직접 완료 표시: a, b, c (+2)')
  const long = changesLine([{ kind: 'dropped', text: 'x'.repeat(100) }])
  expect(long?.includes('\n')).toBe(false)
  expect((long ?? '').length).toBeLessThan(80)
  expect(changesLine([{ kind: 'answered', text: 'A?' }])).toBe('사용자가 직접 결정 대기에서 지움: A?')
})

test('the task mirror adds, marks done and removes only its own steps', async () => {
  const hand = base() // 요리하기 (3 children), 컴퓨터로 놀기, 마무리 숙제하기 (2 children)
  // add: new step at the end; an existing text (any depth) is left alone and not ours
  const a = mirrorAdd(hand, '테스트 돌리기')
  expect(a.isOwn).toBe(true)
  expect(a.doc.plan.map(n => n.text)).toEqual(['요리하기', '컴퓨터로 놀기', '마무리 숙제하기', '테스트 돌리기'])
  expect(mirrorAdd(hand, '컴퓨터로 놀기')).toEqual({ doc: hand, isOwn: false })
  expect(mirrorAdd(hand, '수학')).toEqual({ doc: hand, isOwn: false })
  // done
  expect(mirrorDone(a.doc, '테스트 돌리기').plan[3]?.isDone).toBe(true)
  expect(mirrorDone(hand, '없는 일')).toBe(hand)
  // remove: ours goes, order of the rest kept; a step with substeps stays
  expect(mirrorRemove(a.doc, '테스트 돌리기').plan.map(n => n.text)).toEqual(['요리하기', '컴퓨터로 놀기', '마무리 숙제하기'])
  expect(mirrorRemove(hand, '요리하기')).toBe(hand)
  // todos: add missing, done when completed, no replace
  const t = mirrorTodos(hand, [
    { content: '컴퓨터로 놀기', status: 'completed' },
    { content: '새 할 일', status: 'pending' },
  ])
  expect(t.plan.map(n => n.text)).toEqual(['요리하기', '컴퓨터로 놀기', '마무리 숙제하기', '새 할 일'])
  expect(t.plan[1]?.isDone).toBe(true)
  expect(t.plan[0]).toEqual(hand.plan[0])
  expect(mirrorTodos(t, []).plan).toEqual(t.plan)
})

test('an open step is what opens the gate', async () => {
  expect(hasOpenStep(emptyDoc())).toBe(false)
  expect(hasOpenStep(base())).toBe(true)
  expect(hasOpenStep(markDone(base(), '1 2 3').doc)).toBe(false)
  expect(hasOpenStep(markDone(base(), '1 3').doc)).toBe(true) // 2 is still open
  expect(hasOpenStep({ ...emptyDoc(), decisions: ['A?'], deferred: ['x'], focus: 'f' })).toBe(false) // only plan steps count
  expect(GATE_DENY.length).toBeLessThan(120)
})

test('which paths the gate covers: inside the root only, never OPEN_ITEMS, Windows-safe', async () => {
  const cases: [string | undefined, string, boolean][] = [
    ['C:\\proj\\src\\a.ts', 'C:\\proj', true],
    ['C:/proj/src/a.ts', 'C:\\proj', true],
    ['c:\\PROJ\\Src\\a.ts', 'C:\\proj\\', true], // case and trailing separator
    ['C:\\proj', 'C:\\proj', true],
    ['C:\\proj2\\a.ts', 'C:\\proj', false], // sibling with the same prefix
    ['C:\\Users\\me\\AppData\\Local\\Temp\\x.txt', 'C:\\proj', false],
    ['C:\\Users\\me\\.claude\\projects\\p\\memory\\m.md', 'C:\\proj', false],
    ['C:\\proj\\..\\other\\a.ts', 'C:\\proj', false], // .. leaves the root
    ['C:\\proj\\src\\..\\a.ts', 'C:\\proj', true],
    ['C:\\proj\\OPEN_ITEMS\\2026-11-23-abcd.md', 'C:\\proj', false],
    ['c:/proj/open_items/x.md', 'C:\\proj', false],
    ['C:\\proj\\OPEN_ITEMS2\\x.md', 'C:\\proj', true],
    ['C:\\proj\\a\\OPEN_ITEMS\\x.md', 'C:\\proj', true], // only the root-level folder is exempt
    ['/home/u/proj/src/a.ts', '/home/u/proj', true],
    ['/home/u/proj/OPEN_ITEMS/x.md', '/home/u/proj/', false],
    ['/home/u/Proj/a.ts', '/home/u/proj', false], // POSIX is case sensitive
    ['/tmp/x', '/home/u/proj', false],
    ['src/a.ts', '/home/u/proj', true], // relative: inside the root
    ['OPEN_ITEMS/x.md', 'C:\\proj', false],
    [undefined, 'C:\\proj', true], // an agent call has no path
  ]
  for (const [path, root, want] of cases) expect(isGated(path, root)).toBe(want)
})

const LEADING: string[] = ['+ / - 로 열고 닫히는지 (사용자)', '- 3도 이하', '* 별표', '[x] 표시 확인', '[ ] 빈 칸', '-1 처리', '+ 더하기', '1. 번호처럼']

test('plan text that starts with + - * [x] survives plan, add and the file', async () => {
  for (const text of LEADING) {
    // tool input `plan`: top level and nested (two-space indent)
    const viaPlan = setPlan(emptyDoc(), `${text}\n  ${text}`)
    expect(viaPlan.plan[0]?.text).toBe(text)
    expect(viaPlan.plan[0]?.children[0]?.text).toBe(text)
    expect(viaPlan.plan[0]?.isDone).toBe(false)
    // tool input `add`: top level and under 1
    const viaAdd = addNodes(addNodes(emptyDoc(), text).doc, `1: ${text}`).doc
    expect(viaAdd.plan[0]?.text).toBe(text)
    expect(viaAdd.plan[0]?.children[0]?.text).toBe(text)
    // the file, both line endings, as leaf, parent and in the other sections
    const d = { ...viaPlan, decisions: [text], deferred: [text] }
    for (const eol of ['\n', '\r\n'] as const) expect(parse(serialise(d, eol))).toEqual(d)
    // a done node keeps its text and state through the file
    const done = markDone(viaPlan, '1').doc
    expect(parse(serialise(done, '\n'))).toEqual(done)
  }
})

test('only a bullet followed by a checkbox is a marker in plan input', async () => {
  const d = setPlan(emptyDoc(), ['- [ ] 열린 것', '* [x] 닫힌 것', '+ [X] 대문자', '- [x]붙음', '- [ ]'].join('\n'))
  expect(d.plan.map(n => [n.text, n.isDone])).toEqual([
    ['열린 것', false],
    ['닫힌 것', true],
    ['대문자', true],
    ['- [x]붙음', false], // no space after the box: it is text
  ])
})

// ---- history, agent files, add ids, focus

test('the list file has no record section; the history file round-trips; an old section still parses', async () => {
  const d: Doc = { ...base(), decisions: ['A?'], history: [{ at: '2026-11-24 09:05', text: '결정 답함: 푸시할까요? → 예' }] }
  for (const eol of ['\n', '\r\n'] as const) {
    expect(serialise(d, eol)).not.toContain('지난 기록') // history goes to its own file
    expect(parse(serialise(d, eol)).history).toEqual([])
  }
  // the history file: title, lines, appended in order, both line endings
  const e1 = { at: '2026-11-24 09:05', text: '결정 답함: 푸시할까요? → 예, [뒤]에' }
  const e2 = { at: '2026-11-24 09:06', text: '빠진 단계: 요리하기 › 재료 사기' }
  for (const eol of ['\n', '\r\n'] as const) {
    const first = mergeHistoryFile(undefined, [e1], eol)
    expect(first).toBe(`# 지난 기록${eol}- [2026-11-24 09:05] ${e1.text}${eol}`)
    const both = mergeHistoryFile(first, [e2], eol)
    expect(parseHistory(both)).toEqual([e1, e2])
  }
  // past the cap the oldest lines go
  const many = Array.from({ length: 1003 }, (_, i) => ({ at: 'T', text: `n${i}` }))
  const capped = parseHistory(mergeHistoryFile(undefined, many, '\n'))
  expect(capped.length).toBe(1000)
  expect(capped[0]?.text).toBe('n3')
  expect(historyLine(12, 'OPEN_ITEMS/history/2026-11-24-9f0b4edb.md')).toBe('지난 기록 12건 → OPEN_ITEMS/history/2026-11-24-9f0b4edb.md')
  expect(historyLine(0, 'x')).toBeNull()
  // an old list file with the section still parses (its lines are what the writer migrates)
  const old = '# 진행 상황\n\n## 지금 하던 일\n- 집안일\n\n## 계획\n- [ ] 요리하기\n\n## 사용자 결정 대기\n- [ ] A?\n\n## 미룬 일\n\n## 지난 기록\n- [2026-01-01 00:00] 쓴 줄\n- 손으로 쓴 줄\n'
  expect(parse(old).history).toEqual([{ at: '2026-01-01 00:00', text: '쓴 줄' }, { at: '', text: '손으로 쓴 줄' }])
  expect(parse(old).plan.length).toBe(1)
  expect(parse('# 진행 상황\n\n## 계획\n- [ ] 요리하기\n').history).toEqual([])
  expect(isBlank({ ...emptyDoc(), history: [{ at: '', text: 'x' }] })).toBe(true) // a record alone is not a live item
})

test('answered takes numbers with or without an answer; undefer and removeExact leave a record', async () => {
  const start = { ...base(), decisions: ['첫 질문', '둘째 질문', '셋째 질문'], deferred: ['나중', '더 나중'] }
  const a = applyInput(start, { answered: '1: 예, 푸시 뒤\n3' }, 'T')
  expect(a.doc.decisions).toEqual(['둘째 질문'])
  expect(a.doc.history).toEqual([
    { at: 'T', text: '결정 답함: 첫 질문 → 예, 푸시 뒤' },
    { at: 'T', text: '결정 답함: 셋째 질문' },
  ])
  const b = applyInput(start, { answered: '1 2' }, 'T') // the old form
  expect(b.doc.decisions).toEqual(['셋째 질문'])
  expect(b.doc.history.map(h => h.text)).toEqual(['결정 답함: 첫 질문', '결정 답함: 둘째 질문'])
  expect(applyInput(start, { answered: '9: 없음' }, 'T').errors).toEqual(['answered 9번 없음'])
  expect(applyInput(start, { answered: '9: 없음' }, 'T').doc.history).toEqual([])
  const c = applyInput(start, { undefer: '2: 필요 없어짐' }, 'T')
  expect(c.doc.deferred).toEqual(['나중'])
  expect(c.doc.history).toEqual([{ at: 'T', text: '미룬 일 뺌: 더 나중 → 필요 없어짐' }])
  const e = removeExact(start, ['둘째 질문'], 'T', { '둘째 질문': '네' })
  expect(e.history).toEqual([{ at: 'T', text: '결정 답함: 둘째 질문 → 네' }])
  expect(resolveRow(start, 'deferred', '나중', 'T').doc.history).toEqual([{ at: 'T', text: '사용자가 지움(미룬 일): 나중' }])
  expect(resolveRow(start, 'decisions', '첫 질문', 'T').doc.history).toEqual([{ at: 'T', text: '사용자가 지움(결정): 첫 질문' }])
})

test('replacing the plan records the steps that are gone, with their paths', async () => {
  const d = markDone(base(), '1.1 2').doc // 재료 사기 and 컴퓨터로 놀기 done
  const re = setPlan(d, ['요리하기', '  재료 사기', '  새 단계', '마무리 숙제하기', '  수학'].join('\n'), 'T')
  expect(re.history.map(h => h.text)).toEqual([
    '빠진 단계: 요리하기 › 도구 준비하기',
    '빠진 단계: 요리하기 › 레시피 확인하기',
    '완료 단계: 컴퓨터로 놀기',
    '빠진 단계: 마무리 숙제하기 › 영어',
  ])
  // survivors keep their state and are not listed; the same plan twice adds nothing
  expect(re.plan[0]?.children[0]?.isDone).toBe(true)
  expect(setPlan(re, ['요리하기', '  재료 사기', '  새 단계', '마무리 숙제하기', '  수학'].join('\n'), 'U').history.length).toBe(4)
  // a very different plan is capped
  const big = setPlan(setPlan(emptyDoc(), Array.from({ length: 40 }, (_, i) => `a${i}`).join('\n')), 'x', 'T')
  expect(big.history.length).toBe(31)
  expect(big.history[30]?.text).toBe('… 빠진 단계 10개 더')
  expect(formatList({ ...d, history: re.history })).not.toContain('지난 기록')
  expect(formatList({ ...d, history: re.history })).not.toContain('빠진 단계')
  expect(reminder({ ...d, history: re.history })).toBe(reminder(d))
})

test('agent summaries and agent file names', async () => {
  const a = markDone(setPlan(emptyDoc(), '조사\n  가\n  나\n정리'), '1.1 2').doc
  expect(agentSummary('자료 조사', a)).toBe('에이전트 자료 조사: 가, 정리')
  expect(agentSummary('x', base())).toBeNull()
  const id = 'abcdef12-3456-7890'
  expect(agentFileName(id, 'a1b2')).toBe('abcdef12-a1b2.md')
  expect(agentFileName(id, 'a/b..c')).toBe('abcdef12-a_b__c.md')
  expect(isSessionAgentFile('abcdef12-a1b2.md', id)).toBe(true)
  expect(isSessionAgentFile('99999999-a1b2.md', id)).toBe(false)
  expect(agentIdOfFile('abcdef12-a1b2.md', id)).toBe('a1b2')
  // an agent file name never reads as this session's own list or as another list
  expect(findOwnFile([agentFileName(id, 'a1b2')], id)).toBeUndefined() // and it lives in a sub-folder the listing never opens
  for (const [reason, want] of [['clear', true], ['logout', true], ['prompt_input_exit', true], ['resume', false], ['other', false]] as const) {
    expect(isFinalEnd(reason)).toBe(want)
  }
})

test('add reads "<id>: text" as a parent only with a space after the colon', async () => {
  const d = markDone(base(), '1.1').doc
  const names = (r: ReturnType<typeof addNodes>) => r.doc.plan.map(n => n.text)
  const a = addNodes(d, '10:30 회의')
  expect(a.errors).toEqual([])
  expect(names(a)).toContain('10:30 회의')
  const b = addNodes(d, '1: 하위')
  expect(b.doc.plan[0]?.children.map(n => n.text)).toContain('하위')
  const c = addNodes(d, '1.2: 하위')
  expect(c.doc.plan[0]?.children[1]?.children.map(n => n.text)).toEqual(['하위'])
  const e = addNodes(d, '9: 없는 번호')
  expect(e.errors).toEqual(['add 9번 없음'])
  expect(names(e)).not.toContain('없는 번호')
  const f = addNodes(d, '1:30 회의록')
  expect(names(f)).toContain('1:30 회의록') // looks like an id, but no space: text
  expect(f.doc.plan[0]?.children.length).toBe(3)
})

test('a focus that starts with a box round-trips', async () => {
  for (const focus of ['[x] 표시 확인', '[ ] 빈 칸', '[링크] 정리', '- 대시', '[x]', '평범한 일']) {
    const d = { ...emptyDoc(), focus, plan: base().plan }
    for (const eol of ['\n', '\r\n'] as const) expect(parse(serialise(d, eol)).focus).toBe(focus)
  }
  // a hand-written resolved focus is still dropped
  expect(parse('## 지금 하던 일\n- [x] 끝난 일\n').focus).toBe('')
})

test('check: shouldJudge only for a main-thread first stop with a reply and nothing recorded', () => {
  const none = { isRecorded: false, asked: null, reports: [] }
  const e = { last_assistant_message: '답', stop_hook_active: false }
  expect(shouldJudge(e, none)).toBe(true)
  expect(shouldJudge(e, { ...none, isRecorded: true })).toBe(false)
  expect(shouldJudge({ ...e, agent_id: 'a1' }, none)).toBe(false)
  expect(shouldJudge({ ...e, stop_hook_active: true }, none)).toBe(false)
  expect(shouldJudge({ ...e, last_assistant_message: ' \n' }, none)).toBe(false)
  expect(shouldJudge({ stop_hook_active: false }, none)).toBe(false)
})

test('check: parseVerdict wants a JSON object with a boolean needs_decision', () => {
  expect(parseVerdict('{"needs_decision": true, "question": " A로\\n 갈까요? "}')).toEqual({ needs: true, question: 'A로 갈까요?' })
  expect(parseVerdict('결과: {"needs_decision": false}')).toEqual({ needs: false, question: '' })
  expect(parseVerdict(`{"needs_decision": true, "question": "${'가'.repeat(200)}"}`)?.question.length).toBe(150)
  for (const bad of ['', '모름', '{"needs_decision": "true"}', '{"needs_decision": 1}', '{"question": "x"}', '{x}', '[true]', 'null'])
    expect(parseVerdict(bad)).toBeNull()
})

test('check: judgePrompt keeps the last 1500 characters; messages name the question', () => {
  expect(judgePrompt('가'.repeat(1600))).toBe(`<assistant_message>\n${'가'.repeat(1500)}\n</assistant_message>`)
  expect(blockMessage('A?')).toContain('"A?"')
  expect(lateLine({ isRecorded: false, asked: 'A?', reports: [] })).toContain('[결정 대기 누락]')
  expect(lateLine({ isRecorded: true, asked: 'A?', reports: [] })).toBeNull()
  expect(lateLine({ isRecorded: false, asked: null, reports: [] })).toBeNull()
})

test('report: unverifiedItems table', () => {
  const cases: [string, string, string[]][] = [
    ['heading', '요약\n\n## Unverified\n- a\n- b\n\n## 다음\n- c', ['a', 'b']],
    ['case and "Not verified"', '### NOT VERIFIED (interactive)\n* a\n', ['a']],
    ['Korean headings', '## 확신하지 못하는 것\n- 가\n', ['가']],
    ['Korean 2', '## 확인하지 못한 것\n1. 가\n2. 나\n', ['가', '나']],
    ['Korean 3', '# 미확인\n- 가\n', ['가']],
    ['Korean 4', '## 미검증 항목\n- 가\n', ['가']],
    ['numbered heading', '## 4. Unverified\n- a\n', ['a']],
    ['bold lead-in', '끝.\n\n**Unverified:**\n- a\n- b\n', ['a', 'b']],
    ['bold lead-in without colon', '**미검증**\n- a\n', ['a']],
    ['bold lead-in ends at the next one', '**Unverified**\n- a\n**Next**\n- b\n', ['a']],
    ['section at the very end, no trailing newline', '## Unverified\n- a\n- b', ['a', 'b']],
    ['empty section', '## Unverified\n\n## Next\n- c\n', []],
    ['empty section at the end', '## Unverified\n', []],
    ['none', '## Unverified\n- None\n', []],
    ['없음', '## 미확인\n- 없음.\n', []],
    ['none beside real items stays', '## Unverified\n- a\n- none of the above\n', ['a', 'none of the above']],
    ['nested bullets count once per top-level item', '## Unverified\n- a\n  - a1\n  - a2\n- b\n    - b1\n', ['a', 'b']],
    ['markdown dropped from items', '## Unverified\n- **interactive** session\n', ['interactive session']],
    ['continuation lines are not items', '## Unverified\n- a\n  more of a\n- b\n', ['a', 'b']],
    ['a rule ends the section', '## Unverified\n- a\n---\n- b\n', ['a']],
    ['no section', '## Done\n- a\n', []],
    ['the word in prose is not a section', 'Unverified claims are listed below.\n- a\n', []],
    ['a heading that only contains the word later', '## Not yet verified\n- a\n', []],
    ['code fence lines are not items', '## Unverified\n```\n- x\n```\n- a\n', ['a']],
    ['CRLF', '## Unverified\r\n- a\r\n- b\r\n', ['a', 'b']],
  ]
  for (const [name, text, want] of cases) expect([name, unverifiedItems(text)]).toEqual([name, want])
})

test('report: notes keep one entry per agent and cap what they carry', () => {
  const n = reportNote('조사', '## Unverified\n- ' + ['가'.repeat(60), 'b', 'c', 'd'].join('\n- '))
  expect(n).toEqual({ label: '조사', count: 4, items: ['가'.repeat(40), 'b', 'c'], isTold: false })
  expect(reportNote('조사', '끝')).toBeNull()
  const a = addReport([{ label: 'x', count: 1, items: ['1'], isTold: false }, { label: 'y', count: 1, items: ['1'], isTold: false }], { label: 'x', count: 2, items: ['1', '2'], isTold: false })
  expect(a.map(x => [x.label, x.count])).toEqual([['y', 1], ['x', 2]])
  const many = Array.from({ length: 7 }, (_, i) => ({ label: `a${i}`, count: 1, items: ['i'], isTold: false }))
  expect(reportMessage(many)).toContain('외 2명')
  expect(reportMessage(many.map(x => ({ ...x, isTold: true })))).toBe('')
  expect(reportLateLine(many)).toBeNull()
  expect(reportLateLine([{ ...many[0]!, isTold: true }])).toContain('a0 1건')
})

test('check: judgePrompt and judgeSystem with pending decisions', () => {
  expect(judgePrompt('답')).toBe('<assistant_message>\n답\n</assistant_message>')
  expect(judgeSystem([])).toBe(JUDGE_SYSTEM)
  expect(judgeSystem(['A?'])).toContain(JUDGE_SYSTEM)
  expect(judgeSystem(['A?'])).toContain('<pending_decisions>')
  expect(judgePrompt('답', ['A?', ' B\n?'])).toBe('<pending_decisions>\n- A?\n- B ?\n</pending_decisions>\n<assistant_message>\n답\n</assistant_message>')
})

test('remove takes plan steps by number, with their children, and leaves a record', async () => {
  const start = markDone(base(), '1.1').doc
  const a = applyInput(start, { remove: '1.2 3' }, 'T')
  expect(a.errors).toEqual([])
  expect(a.doc.plan.map(n => n.text)).toEqual(['요리하기', '컴퓨터로 놀기'])
  expect(a.doc.plan[0]?.children.map(n => n.text)).toEqual(['재료 사기', '레시피 확인하기'])
  expect(a.doc.history).toEqual([
    { at: 'T', text: '빠진 단계: 요리하기 › 도구 준비하기' },
    { at: 'T', text: '빠진 단계: 마무리 숙제하기' },
    { at: 'T', text: '빠진 단계: 마무리 숙제하기 › 수학' },
    { at: 'T', text: '빠진 단계: 마무리 숙제하기 › 영어' },
  ])
  // a finished step is recorded as finished; a missing number is one error, the rest goes on
  const b = applyInput(start, { remove: '1.1 3.9 2' }, 'T')
  expect(b.errors).toEqual(['remove 3.9번 없음'])
  expect(b.doc.history.map(h => h.text.split(':')[0])).toEqual(['완료 단계', '빠진 단계'])
  // a parent and its child together: recorded once
  expect(applyInput(start, { remove: '3 3.1' }, 'T').doc.history.length).toBe(3)
  // numbers are read before anything is removed, also next to done
  const c = applyInput(start, { done: '1.2', remove: '1.1 1.2 1.3' }, 'T')
  expect(c.errors).toEqual([])
  expect(c.doc.plan.map(n => n.text)).toEqual(['요리하기', '컴퓨터로 놀기', '마무리 숙제하기'])
  expect(c.doc.plan[0]?.children).toEqual([])
  expect(c.doc.history.map(h => h.text)).toEqual(['완료 단계: 요리하기 › 재료 사기', '완료 단계: 요리하기 › 도구 준비하기', '빠진 단계: 요리하기 › 레시피 확인하기'])
})

test('the old drop field is not silently ignored', async () => {
  const start = { ...base(), deferred: ['나중'] }
  const r = applyInput(start, { drop: '1' } as never, 'T')
  expect(r.errors).toEqual(['drop은 이름이 바뀌었습니다 — 계획 단계는 remove, 미룬 일은 undefer'])
  expect(r.doc.deferred).toEqual(['나중'])
  expect(isWrite({ drop: '1' } as never)).toBe(true)
})
