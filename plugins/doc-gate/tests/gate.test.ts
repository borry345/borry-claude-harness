import { expect, test } from 'claude-code/testing'

import {
  applyEdit,
  applyEdits,
  atText,
  canonRel,
  buildView,
  hashText,
  isLong,
  isProtectedRel,
  longSummary,
  mapSpan,
  outcomeLine,
  parseAt,
  protectedRel,
  relPath,
  shortName,
  splitLines,
  tabLabel,
  toLines,
  validateEdit,
  wasMatches,
} from '../hooks/gate'
import type { LogEntry, Span } from '../hooks/gate'

const ROOT = 'C:\\Users\\me\\proj'

test('protected paths: spellings, case, outside root', async () => {
  const yes = [
    'C:\\Users\\me\\proj\\ORCHESTRATION.md',
    'c:/users/me/proj/orchestration.md',
    '/c/Users/me/proj/CLAUDE.md',
    'HANDOFF.md',
    './CODING_GUIDE.md',
    '.claude\\settings.json',
    '.Claude/Agents/x.md',
    'C:\\Users\\me\\proj\\.claude\\skills\\a\\SKILL.md',
    'sub/../CLAUDE.md',
  ]
  for (const p of yes) expect(protectedRel(ROOT, p), p).not.toBe(null)
  const no = [
    'notes.md',
    'docs/CLAUDE.md',
    'C:\\Users\\me\\other\\CLAUDE.md',
    '.claude/settings.local.json',
    '.claude/agents',
    '../CLAUDE.md',
    'C:\\Users\\me\\proj',
  ]
  for (const p of no) expect(protectedRel(ROOT, p), p).toBe(null)
  expect(relPath(ROOT, 'C:\\Users\\me\\proj\\a\\b.md')).toBe('a/b.md')
  expect(isProtectedRel('.claude/skills/')).toBe(false)
  expect(canonRel('orchestration.md')).toBe('ORCHESTRATION.md')
  expect(canonRel('docs/x.md')).toBe('docs/x.md')
})

test('at parsing', async () => {
  expect(parseAt('49', 100)).toEqual({ span: { s: 49, e: 49, insert: false } })
  expect(parseAt('49-51', 100)).toEqual({ span: { s: 49, e: 51, insert: false } })
  expect(parseAt('49+', 100)).toEqual({ span: { s: 50, e: 49, insert: true } })
  expect(parseAt('0+', 100)).toEqual({ span: { s: 1, e: 0, insert: true } })
  expect(parseAt(' 3 ', 5)).toEqual({ span: { s: 3, e: 3, insert: false } })
  for (const bad of ['', 'a', '0', '5-3', '6', '1-6', '6+', '1-2+', '-1']) expect('err' in parseAt(bad, 5), bad).toBe(true)
  expect(atText({ s: 50, e: 49, insert: true })).toBe('49+')
  expect(atText({ s: 4, e: 6, insert: false })).toBe('4-6')
})

test('staleness check', async () => {
  expect(wasMatches('- **결정이 확정되면', '- **결정이 확정')).toBe(true)
  expect(wasMatches('- **결정이 확정되면', '- **결')).toBe(false)
  expect(wasMatches('짧은 줄', '짧은 줄')).toBe(true)
  expect(wasMatches('', '')).toBe(true)
  expect(wasMatches('abcdefghij', 'abcdefgX')).toBe(false)
  expect(wasMatches('\uFEFF# Title line', '# Title l')).toBe(true)
  const lines = splitLines('first line here\nsecond line here\n')
  expect(validateEdit(lines, { f: 'x', at: '2', was: 'second l', to: '', why: '' })).toEqual({ span: { s: 2, e: 2, insert: false } })
  expect(validateEdit(lines, { f: 'x', at: '2', was: 'first li', to: '', why: '' })).toEqual({ err: 'was 불일치' })
  expect(validateEdit(lines, { f: 'x', at: '2', was: 'sec', to: '', why: '' })).toEqual({ err: 'was 8자 이상 필요' })
  // insert after line 1 checks line 1; at the top nothing is checked
  expect('span' in validateEdit(lines, { f: 'x', at: '1+', was: 'first li', to: 'n', why: '' })).toBe(true)
  expect('span' in validateEdit(lines, { f: 'x', at: '0+', was: '', to: 'n', why: '' })).toBe(true)
})

test('applying keeps bytes outside the range: CRLF, LF, no final newline, BOM', async () => {
  const crlf = 'a1\r\nb2\r\nc3\r\n'
  expect(applyEdit(crlf, { s: 2, e: 2, insert: false }, 'X\nY')).toBe('a1\r\nX\r\nY\r\nc3\r\n')
  expect(applyEdit(crlf, { s: 4, e: 3, insert: true }, 'd4')).toBe('a1\r\nb2\r\nc3\r\nd4\r\n')
  expect(applyEdit(crlf, { s: 1, e: 0, insert: true }, 'top')).toBe('top\r\na1\r\nb2\r\nc3\r\n')
  expect(applyEdit(crlf, { s: 2, e: 2, insert: false }, '')).toBe('a1\r\nc3\r\n')
  const lf = 'a1\nb2\nc3'
  expect(applyEdit(lf, { s: 3, e: 3, insert: false }, 'Z')).toBe('a1\nb2\nZ')
  expect(applyEdit(lf, { s: 4, e: 3, insert: true }, 'd4')).toBe('a1\nb2\nc3\nd4')
  expect(applyEdit(lf, { s: 3, e: 3, insert: false }, '')).toBe('a1\nb2')
  expect(applyEdit('a1\nb2\n', { s: 2, e: 2, insert: false }, '')).toBe('a1\n')
  expect(applyEdit('only\n', { s: 1, e: 1, insert: false }, 'new\n')).toBe('new\n')
  expect(applyEdit('\uFEFFbom\nx\n', { s: 2, e: 2, insert: false }, 'y')).toBe('\uFEFFbom\ny\n')
  // mixed endings: untouched lines keep their own
  expect(applyEdit('a\r\nb\nc\r\n', { s: 2, e: 2, insert: false }, 'B')).toBe('a\r\nB\nc\r\n')
  expect(applyEdit('', { s: 1, e: 0, insert: true }, 'x')).toBe('x\n')
  expect(toLines('a\n')).toEqual(['a'])
  expect(toLines('\n')).toEqual([''])
  expect(toLines('')).toEqual([])
})

test('several edits to one file apply the same in any order, bottom-up', async () => {
  const text = Array.from({ length: 12 }, (_, i) => `line number ${i + 1}`).join('\r\n') + '\r\n'
  const edits = [
    { span: { s: 2, e: 3, insert: false }, to: 'two\nthree\nthree-b' },
    { span: { s: 7, e: 7, insert: false }, to: '' },
    { span: { s: 10, e: 9, insert: true }, to: 'after nine' },
    { span: { s: 1, e: 0, insert: true }, to: 'top' },
  ] as { span: Span; to: string }[]
  const want = applyEdits(text, edits)
  expect(want).toBeDefined()
  const lines = (want as string).split('\r\n')
  expect(lines.slice(0, 6)).toEqual(['top', 'line number 1', 'two', 'three', 'three-b', 'line number 4'])
  expect(lines).not.toContain('line number 7')
  expect(lines[lines.indexOf('line number 9') + 1]).toBe('after nine')
  expect(applyEdits(text, [...edits].reverse())).toBe(want)

  // The same edits approved one by one, in every order, through mapSpan, give the same file.
  const orders = [
    [0, 1, 2, 3],
    [3, 2, 1, 0],
    [1, 3, 0, 2],
    [2, 0, 3, 1],
  ]
  for (const order of orders) {
    let cur = text
    let ver = 0
    const log: LogEntry[] = []
    for (const k of order) {
      const ed = edits[k] as { span: Span; to: string }
      const mapped = mapSpan(ed.span, 0, log) as Span
      expect(mapped).not.toBe(null)
      cur = applyEdit(cur, mapped, ed.to)
      ver += 1
      const delta = toLines(ed.to).length - (mapped.e - mapped.s + 1)
      log.push({ ver, s: mapped.s, e: mapped.e, delta })
    }
    expect(cur, order.join()).toBe(want)
  }
})

test('overlapping edits are refused', async () => {
  const t = 'a\nb\nc\nd\n'
  expect(applyEdits(t, [{ span: { s: 1, e: 2, insert: false }, to: 'x' }, { span: { s: 2, e: 3, insert: false }, to: 'y' }])).toBeUndefined()
  expect(mapSpan({ s: 2, e: 3, insert: false }, 0, [{ ver: 1, s: 3, e: 4, delta: -1 }])).toBe(null)
  expect(mapSpan({ s: 2, e: 3, insert: false }, 1, [{ ver: 1, s: 3, e: 4, delta: -1 }])).toEqual({ s: 2, e: 3, insert: false })
  // an insert at the edge of a replaced block is not an overlap
  expect(applyEdits(t, [{ span: { s: 3, e: 2, insert: true }, to: 'n' }, { span: { s: 3, e: 3, insert: false }, to: 'C' }])).toBe('a\nb\nn\nC\nd\n')
})

test('tab labels and the long-edit rule', async () => {
  expect(tabLabel(1, 'ORCHESTRATION.md', { s: 49, e: 49, insert: false })).toBe('1 ORCH:49')
  expect(tabLabel(2, 'CLAUDE.md', { s: 5, e: 7, insert: false })).toBe('2 CLAUDE:5-7')
  expect(tabLabel(3, 'HANDOFF.md', { s: 10, e: 9, insert: true })).toBe('3 HAND:9+')
  expect(shortName('.claude/skills/eol-audit/SKILL.md')).toBe('skill/eol-audit')
  expect(shortName('.claude/agents/doc-writer.md')).toBe('agent/doc-writer')
  expect(isLong({ s: 1, e: 6, insert: false }, 6)).toBe(false)
  expect(isLong({ s: 1, e: 7, insert: false }, 1)).toBe(true)
  expect(isLong({ s: 1, e: 1, insert: false }, 7)).toBe(true)
  expect(isLong({ s: 5, e: 4, insert: true }, 7)).toBe(true)
  expect(longSummary(12, 9)).toBe('문단 단위 수정: 12행 → 9행')
})

test('view: context and previews', async () => {
  const lines = splitLines(Array.from({ length: 20 }, (_, i) => `L${i + 1}`).join('\n'))
  const v = buildView(lines, { s: 10, e: 10, insert: false }, 'N', false)
  expect(v).toMatchObject({ before: ['L8', 'L9'], after: ['L11', 'L12'], beforeStart: 8, oldLines: ['L10'], newLines: ['N'] })
  const top = buildView(lines, { s: 1, e: 0, insert: true }, 'N', false)
  expect(top).toMatchObject({ before: [], after: ['L1', 'L2'], beforeStart: 1, oldLines: [] })
  const long = buildView(lines, { s: 2, e: 10, insert: false }, 'a\nb\nc\nd\ne\nf\ng', true)
  expect(long.oldLines).toEqual(['L2', 'L3', 'L4'])
  expect(long.newLines).toEqual(['a', 'b', 'c'])
  expect([long.oldCount, long.newCount]).toEqual([9, 7])
})

test('outcome line and hash', async () => {
  expect(outcomeLine([{ n: 1, status: 'applied' }, { n: 2, status: 'applied' }, { n: 3, status: 'rejected' }], 0)).toBe(
    'doc_gate 결과: 적용 2 · 거절 1(3번) · 오류 0',
  )
  expect(outcomeLine([{ n: 4, status: 'error', note: '파일이 바뀜' }], 2)).toBe('doc_gate 결과: 적용 0 · 거절 0 · 오류 1(4번 파일이 바뀜) · 대기 2')
  expect(hashText('a')).not.toBe(hashText('b'))
  expect(hashText('same')).toBe(hashText('same'))
})
