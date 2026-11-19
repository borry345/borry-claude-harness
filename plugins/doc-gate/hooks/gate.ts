// Pure logic of doc-gate: no `$`, no I/O. Everything here is unit-tested.

// The one list of protected paths, relative to the session root, matched
// case-insensitively with forward slashes.
export const PROTECTED_FILES: readonly string[] = [
  'CLAUDE.md',
  'HANDOFF.md',
  'ORCHESTRATION.md',
  'CODING_GUIDE.md',
  '.claude/settings.json',
]
export const PROTECTED_DIRS: readonly string[] = ['.claude/agents/', '.claude/skills/']

// An edit that removes or adds more lines than this is sent to the editor.
export const LONG_LIMIT = 6
// Unchanged context lines shown before and after a short edit.
export const CONTEXT_LINES = 2
// Old / new lines previewed for a long edit.
export const PREVIEW_LINES = 3

export const MSG = {
  noSurface: '화면이 없어 승인받을 수 없습니다 — 적용 안 함 (직접 수정도 불가)',
  notTarget: '대상 아님 — 편집 도구를 쓰세요',
  directEdit: '지시 문서는 직접 고칠 수 없습니다 — doc_gate로 제안하세요',
  subagent: '하위 에이전트는 제안할 수 없습니다 — PM에게 보고하세요',
  stale: '파일이 바뀜',
  overlap: '범위 겹침',
} as const

// ---------------------------------------------------------------- paths

const slash = (p: string): string => p.replace(/\\/g, '/')

// Resolves `.` and `..`; returns undefined when `..` climbs above the start.
function squash(path: string): string | undefined {
  const parts = path.split('/')
  const out: string[] = []
  for (let i = 0; i < parts.length; i++) {
    const part = parts[i] as string
    if (part === '.' || (part === '' && i > 0)) continue
    if (part === '..') {
      if (out.length === 0 || (out.length === 1 && (out[0] === '' || /^[A-Za-z]:$/.test(out[0] as string)))) return undefined
      out.pop()
      continue
    }
    out.push(part)
  }
  return out.join('/')
}

// The path relative to `root` (original case), or null when it lies outside it.
export function relPath(root: string, path: string): string | null {
  let r = slash(path.trim())
  const base = slash(root).replace(/\/+$/, '')
  // Git Bash spelling /c/Users/... against a drive root.
  if (/^\/[A-Za-z]\//.test(r) && /^[A-Za-z]:/.test(base)) r = `${r[1]}:${r.slice(2)}`
  const squashed = squash(r)
  if (squashed === undefined) return null
  r = squashed
  const isAbs = /^([A-Za-z]:)?\//.test(r)
  if (isAbs) {
    const prefix = `${base.toLowerCase()}/`
    if (!r.toLowerCase().startsWith(prefix)) return null
    const rel = r.slice(base.length + 1)
    return rel === '' ? null : rel
  }
  return r === '' ? null : r
}

// A protected file in its listed spelling (orchestration.md -> ORCHESTRATION.md).
export function canonRel(rel: string): string {
  const l = rel.toLowerCase()
  return PROTECTED_FILES.find(f => f.toLowerCase() === l) ?? rel
}

export function isProtectedRel(rel: string): boolean {
  const l = rel.toLowerCase()
  if (PROTECTED_FILES.some(f => f.toLowerCase() === l)) return true
  return PROTECTED_DIRS.some(d => l.startsWith(d) && l.length > d.length)
}

// The relative path when `path` is a protected file under `root`, else null.
export function protectedRel(root: string, path: string): string | null {
  const rel = relPath(root, path)
  return rel !== null && isProtectedRel(rel) ? rel : null
}

// ---------------------------------------------------------------- lines

export type Line = { body: string; term: string }

export function splitLines(text: string): Line[] {
  const out: Line[] = []
  const re = /\r\n|\n|\r/g
  let last = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(text)) !== null) {
    out.push({ body: text.slice(last, m.index), term: m[0] })
    last = m.index + m[0].length
  }
  if (last < text.length) out.push({ body: text.slice(last), term: '' })
  return out
}

export const joinLines = (lines: readonly Line[]): string => lines.map(l => l.body + l.term).join('')

const fileEol = (lines: readonly Line[]): string => lines.find(l => l.term !== '')?.term ?? '\n'

// The new text of an edit: one line break, optionally ending the text, is not a line.
export function toLines(to: string): string[] {
  if (to === '') return []
  return to.replace(/(\r\n|\n|\r)$/, '').split(/\r\n|\n|\r/)
}

// ---------------------------------------------------------------- at / was

// Lines s..e (1-based, inclusive) are replaced; an insert has e = s - 1.
export type Span = { s: number; e: number; insert: boolean }

export function parseAt(at: string, lineCount: number): { span: Span } | { err: string } {
  const m = /^(\d+)(?:-(\d+))?(\+)?$/.exec(at.trim())
  if (m === null || (m[3] !== undefined && m[2] !== undefined)) return { err: 'at 형식 오류' }
  const a = Number(m[1])
  if (m[3] !== undefined) {
    if (a > lineCount) return { err: `at 범위 밖(${lineCount}행)` }
    return { span: { s: a + 1, e: a, insert: true } }
  }
  const b = m[2] === undefined ? a : Number(m[2])
  if (a < 1 || b < a || b > lineCount) return { err: `at 범위 밖(${lineCount}행)` }
  return { span: { s: a, e: b, insert: false } }
}

// The 1-based line whose start `was` must match; 0 for an insert at the top.
export const wasLine = (span: Span): number => (span.insert ? span.s - 1 : span.s)

export function wasMatches(body: string, was: string): boolean {
  const b = body.replace(/^﻿/, '')
  if (b.trim() === '') return was.trim() === ''
  return was !== '' && b.startsWith(was) && (was.length >= 8 || was.length === b.length)
}

export function atText(span: Span): string {
  if (span.insert) return `${span.s - 1}+`
  return span.s === span.e ? `${span.s}` : `${span.s}-${span.e}`
}

export type RawEdit = { f: string; at: string; was: string; to: string; why: string }

// Checks one edit against the lines on disk: the span, or a one-line reason.
export function validateEdit(lines: readonly Line[], edit: RawEdit): { span: Span } | { err: string } {
  const parsed = parseAt(edit.at, lines.length)
  if ('err' in parsed) return parsed
  const wl = wasLine(parsed.span)
  if (wl > 0 && !wasMatches((lines[wl - 1] as Line).body, edit.was)) {
    return { err: edit.was.length < 8 && edit.was !== '' ? 'was 8자 이상 필요' : 'was 불일치' }
  }
  return parsed
}

export const spansOverlap = (a: Span, b: Span): boolean => {
  if (a.insert && b.insert) return a.s === b.s
  if (a.insert) return a.s > b.s && a.s <= b.e
  if (b.insert) return b.s > a.s && b.s <= a.e
  return a.s <= b.e && b.s <= a.e
}

// ---------------------------------------------------------------- applying

// Applies one edit; bytes outside the edited lines stay exactly as they were.
export function applyEdit(text: string, span: Span, to: string): string {
  const lines = splitLines(text)
  const bodies = toLines(to)
  const before = lines.slice(0, span.s - 1)
  const removed = lines.slice(span.s - 1, span.e)
  const after = lines.slice(span.e)
  const eol = removed[0]?.term || before[before.length - 1]?.term || fileEol(lines)
  const out: Line[] = [...before.map(l => ({ ...l })), ...bodies.map(body => ({ body, term: eol })), ...after.map(l => ({ ...l }))]
  const lastOrig = lines[lines.length - 1]
  const reachesEof = after.length === 0
  for (let i = 0; i < out.length - 1; i++) {
    const l = out[i] as Line
    if (l.term === '') l.term = eol
  }
  if (reachesEof && out.length > 0) {
    const last = out[out.length - 1] as Line
    if (lastOrig === undefined) last.term = eol
    else if (lastOrig.term === '') last.term = ''
    else if (bodies.length > 0) last.term = lastOrig.term
    else if (last.term === '') last.term = lastOrig.term
  }
  return joinLines(out)
}

// Applies several edits of one file, all numbered against `text`, bottom-up.
// Returns undefined when two of them overlap.
export function applyEdits(text: string, edits: readonly { span: Span; to: string }[]): string | undefined {
  const sorted = [...edits].sort((a, b) => b.span.s - a.span.s || b.span.e - a.span.e)
  for (let i = 0; i < sorted.length; i++) {
    for (let j = i + 1; j < sorted.length; j++) {
      if (spansOverlap((sorted[i] as { span: Span }).span, (sorted[j] as { span: Span }).span)) return undefined
    }
  }
  let cur = text
  for (const e of sorted) cur = applyEdit(cur, e.span, e.to)
  return cur
}

// How many lines the edit adds (negative: removes).
export const deltaOf = (span: Span, to: string): number => toLines(to).length - (span.e - span.s + 1)

// ---------------------------------------------------------------- shifting

export type LogEntry = { ver: number; s: number; e: number; delta: number }

// Moves a span numbered against version `baseVer` of a file through the edits
// applied since (each numbered against the file just before it was applied).
// Returns null when an applied edit overlaps it.
export function mapSpan(span: Span, baseVer: number, log: readonly LogEntry[]): Span | null {
  let cur = span
  for (const entry of log) {
    if (entry.ver <= baseVer) continue
    if (entry.e < cur.s) cur = { ...cur, s: cur.s + entry.delta, e: cur.e + entry.delta }
    else if (entry.s > cur.e) continue
    else return null
  }
  return cur
}

// 32-bit FNV-1a over the UTF-16 code units, with the length: a change detector.
export function hashText(text: string): string {
  let h = 0x811c9dc5
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i)
    h = Math.imul(h, 0x01000193) >>> 0
  }
  return `${h.toString(16)}-${text.length}`
}

// ---------------------------------------------------------------- display

const ABBR: Record<string, string> = {
  'claude.md': 'CLAUDE',
  'handoff.md': 'HAND',
  'orchestration.md': 'ORCH',
  'coding_guide.md': 'CODING',
  '.claude/settings.json': 'settings',
}

export function shortName(file: string): string {
  const l = file.toLowerCase()
  const abbr = ABBR[l]
  if (abbr !== undefined) return abbr
  const parts = file.split('/')
  const base = (parts[parts.length - 1] as string).replace(/\.[^.]*$/, '')
  if (l.startsWith('.claude/agents/')) return `agent/${base}`
  if (l.startsWith('.claude/skills/')) return `skill/${parts[2] ?? base}`
  return base.slice(0, 8)
}

export const tabLabel = (n: number, file: string, span: Span): string => `${n} ${shortName(file)}:${atText(span)}`

export const isLong = (span: Span, newCount: number): boolean =>
  span.e - span.s + 1 > LONG_LIMIT || newCount > LONG_LIMIT

export const longSummary = (removed: number, added: number): string => `문단 단위 수정: ${removed}행 → ${added}행`

// What a tab shows, read from the lines on disk when the edit was proposed.
export type View = {
  before: string[]
  after: string[]
  beforeStart: number
  oldLines: string[]
  newLines: string[]
  oldCount: number
  newCount: number
}

export function buildView(lines: readonly Line[], span: Span, to: string, long: boolean): View {
  const bodies = toLines(to)
  const from = Math.max(0, span.s - 1 - CONTEXT_LINES)
  const old = lines.slice(span.s - 1, span.e).map(l => l.body)
  return {
    before: lines.slice(from, span.s - 1).map(l => l.body),
    after: lines.slice(span.e, span.e + CONTEXT_LINES).map(l => l.body),
    beforeStart: from + 1,
    oldLines: long ? old.slice(0, PREVIEW_LINES) : old,
    newLines: long ? bodies.slice(0, PREVIEW_LINES) : bodies,
    oldCount: old.length,
    newCount: bodies.length,
  }
}

export type Outcome = { n: number; status: 'pending' | 'applied' | 'rejected' | 'error'; note?: string }

// The one line the model gets with its next prompt.
export function outcomeLine(done: readonly Outcome[], pending: number, prefix = 'doc_gate 결과: '): string {
  const applied = done.filter(o => o.status === 'applied').length
  const rej = done.filter(o => o.status === 'rejected')
  const err = done.filter(o => o.status === 'error')
  const nums = (xs: readonly Outcome[], withNote: boolean): string =>
    xs.length === 0 ? '' : `(${xs.map(o => `${o.n}번${withNote && o.note ? ` ${o.note}` : ''}`).join(', ')})`
  const tail = pending > 0 ? ` · 대기 ${pending}` : ''
  return `${prefix}적용 ${applied} · 거절 ${rej.length}${nums(rej, false)} · 오류 ${err.length}${nums(err, true)}${tail}`
}

// ---------------------------------------------------------------- dialog

export const ANSWERS = { yes: '승인', no: '거절', yesAll: '전부 승인', noAll: '전부 거절' } as const
export type Answer = 'yes' | 'no' | 'yesAll' | 'noAll'

// The dialog's options: the all-at-once pair only while more than one edit waits.
export const askOptions = (waiting: number): string[] =>
  waiting > 1 ? [ANSWERS.yes, ANSWERS.no, ANSWERS.yesAll, ANSWERS.noAll] : [ANSWERS.yes, ANSWERS.no]

// Anything but an exact label (the dialog's free-text "Other" included) is a refusal.
export function parseAnswer(answer: string): Answer {
  const a = answer.trim()
  if (a === ANSWERS.yes) return 'yes'
  if (a === ANSWERS.yesAll) return 'yesAll'
  if (a === ANSWERS.noAll) return 'noAll'
  return 'no'
}

export type AskItem = {
  file: string
  s: number
  e: number
  long: boolean
  why: string
  proposedPath?: string
  view: View
}

// The dialog's question: what changes, in a few lines.
export function askText(it: AskItem, pos: number, total: number): string {
  const v = it.view
  const span: Span = { s: it.s, e: it.e, insert: it.e < it.s }
  const head = `[${pos}/${total}] ${it.file}  ${span.insert ? `${it.s - 1}행 뒤에 추가` : atText(span) + '행'}`
  const rows: string[] = [head]
  if (it.long) {
    rows.push(longSummary(v.oldCount, v.newCount))
    v.oldLines.forEach((t, k) => rows.push(`- ${it.s + k}  ${t}`))
    v.newLines.forEach((t, k) => rows.push(`+ ${it.s + k}  ${t}`))
    rows.push(`실제 파일: ${it.file}:${it.s}`)
    rows.push(`제안 파일: ${it.proposedPath ?? ''}`)
    rows.push('문단 크기의 수정은 편집기에서 두 파일을 나란히 열어 비교하세요.')
  } else {
    v.oldLines.forEach((t, k) => rows.push(`- ${it.s + k}  ${t}`))
    v.newLines.forEach((t, k) => rows.push(`+ ${it.s + k}  ${t}`))
  }
  if (it.why !== '') rows.push(`사유: ${it.why}`)
  rows.push('적용할까요?')
  return rows.join('\n')
}
