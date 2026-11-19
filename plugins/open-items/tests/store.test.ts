import { expect, test } from 'claude-code/testing'

import {
  applyInput,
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
    drop: '1',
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
