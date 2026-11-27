// Pure helpers for OPEN_ITEMS.md: parse, serialise, plan tree, combined-call
// application, formatting. No `$` access here, so everything is testable alone.

export type Node = { text: string; isDone: boolean; children: Node[] }
export type HistoryEntry = { at: string; text: string }
export type Doc = { focus: string; plan: Node[]; decisions: string[]; deferred: string[]; history: HistoryEntry[] }
export type Eol = '\r\n' | '\n'

export const EMPTY: Doc = { focus: '', plan: [], decisions: [], deferred: [], history: [] }
export const emptyDoc = (): Doc => ({ focus: '', plan: [], decisions: [], deferred: [], history: [] })

export const H_TITLE = '# 진행 상황'
export const H_FOCUS = '## 지금 하던 일'
export const H_PLAN = '## 계획'
export const H_DECISIONS = '## 사용자 결정 대기'
export const H_DEFERRED = '## 미룬 일'
export const H_HISTORY = '## 지난 기록'

const PLACEHOLDERS = new Set(['', '-', '없음', '(없음)', '<없음>'])
const SEP = ' › '

export const oneLine = (s: string): string => s.replace(/\s+/g, ' ').trim()

export const detectEol = (text: string): Eol =>
  text.includes('\r\n') ? '\r\n' : '\n'

// ---------------------------------------------------------------- tree basics

// A parent is done exactly when all its children are; leaves keep their own flag.
export function norm(nodes: readonly Node[]): Node[] {
  return nodes.map(n => {
    const children = norm(n.children)
    return {
      text: n.text,
      children,
      isDone: children.length > 0 ? children.every(c => c.isDone) : n.isDone,
    }
  })
}

const setAllDone = (n: Node): Node => ({
  ...n,
  isDone: true,
  children: n.children.map(setAllDone),
})

const setAllTo = (n: Node, isDone: boolean): Node => ({
  ...n,
  isDone,
  children: n.children.map(c => setAllTo(c, isDone)),
})

export const leafStats = (nodes: readonly Node[]): { done: number; total: number } => {
  let done = 0
  let total = 0
  const walk = (list: readonly Node[]) => {
    for (const n of list) {
      if (n.children.length > 0) walk(n.children)
      else {
        total += 1
        if (n.isDone) done += 1
      }
    }
  }
  walk(nodes)
  return { done, total }
}

export const progress = (d: Doc): { done: number; total: number } => leafStats(d.plan)

export type Current = { id: string; path: string[] }

// The first undone leaf in plan order.
export function current(d: Doc): Current | undefined {
  const walk = (list: readonly Node[], prefix: number[], path: string[]): Current | undefined => {
    for (let i = 0; i < list.length; i++) {
      const n = list[i] as Node
      const ids = [...prefix, i + 1]
      const p = [...path, n.text]
      if (n.children.length > 0) {
        const hit = walk(n.children, ids, p)
        if (hit) return hit
      } else if (!n.isDone) {
        return { id: ids.join('.'), path: p }
      }
    }
    return undefined
  }
  return walk(d.plan, [], [])
}

export const currentText = (d: Doc): string | undefined => current(d)?.path.join(SEP)

// A plan with every leaf done counts as empty (it stays in the file).
export const isEmpty = (d: Doc): boolean =>
  d.focus === '' && current(d) === undefined && d.decisions.length === 0 && d.deferred.length === 0

// Only a wholly blank doc gets the pane's hint.
export const isBlank = (d: Doc): boolean =>
  d.focus === '' && d.plan.length === 0 && d.decisions.length === 0 && d.deferred.length === 0

function nodeAt(plan: readonly Node[], id: string): { list: Node[]; index: number } | undefined {
  const parts = id.split('.').map(Number)
  if (parts.length === 0 || parts.some(p => !Number.isInteger(p) || p < 1)) return undefined
  let list = plan as Node[]
  for (let k = 0; k < parts.length; k++) {
    const i = (parts[k] as number) - 1
    const n = list[i]
    if (!n) return undefined
    if (k === parts.length - 1) return { list, index: i }
    list = n.children
  }
  return undefined
}

const cloneTree = (nodes: readonly Node[]): Node[] =>
  nodes.map(n => ({ ...n, children: cloneTree(n.children) }))

// ------------------------------------------------------------- parse / write

type Entry = { indent: number; text: string; isChecked: boolean }

const indentOf = (ws: string): number => ws.replace(/\t/g, '    ').length

function build(entries: readonly Entry[]): Node[] {
  const root: Node[] = []
  const stack: { indent: number; node: Node }[] = []
  for (const e of entries) {
    while (stack.length > 0 && (stack[stack.length - 1] as { indent: number }).indent >= e.indent) stack.pop()
    const node: Node = { text: e.text, isDone: e.isChecked, children: [] }
    const top = stack[stack.length - 1]
    ;(top ? top.node.children : root).push(node)
    stack.push({ indent: e.indent, node })
  }
  return root
}

// Tolerant parse: any bullet style, optional checkbox, tabs or 2-4 space
// indents, unknown sections and stray lines ignored. Checked decisions and
// deferred items are dropped (resolved); checked plan nodes are kept.
// Both the old and the new title are accepted.
export function parse(raw: string): Doc {
  const text = raw.startsWith('﻿') ? raw.slice(1) : raw
  const doc = emptyDoc()
  const planEntries: Entry[] = []
  let section: 'focus' | 'plan' | 'decisions' | 'deferred' | 'history' | null = null

  for (const line of text.split(/\r?\n/)) {
    const head = /^\s*#{1,6}\s+(.*)$/.exec(line)
    if (head) {
      const title = head[1] ?? ''
      section = title.includes('계획')
        ? 'plan'
        : title.includes('지금') || title.includes('하던')
          ? 'focus'
          : title.includes('결정')
            ? 'decisions'
            : title.includes('미룬')
              ? 'deferred'
              : title.includes('지난')
                ? 'history'
                : null
      continue
    }
    if (section === null) continue
    if (section === 'history') {
      const h = /^\s*[-*+]\s+(?:\[([^\]]*)\]\s*)?(.*)$/.exec(line)
      const text = oneLine(h?.[2] ?? '')
      if (h && text !== '') doc.history.push({ at: oneLine(h[1] ?? ''), text })
      continue
    }

    const bullet = /^(\s*)[-*+]\s+(?:\[([ xX]?)\]\s*)?(.*)$/.exec(line)
    const isChecked = bullet !== null && (bullet[2] === 'x' || bullet[2] === 'X')
    const body = oneLine(bullet ? (bullet[3] ?? '') : line)
    if (PLACEHOLDERS.has(body)) continue

    if (section === 'plan') {
      if (bullet) planEntries.push({ indent: indentOf(bullet[1] ?? ''), text: body, isChecked })
    } else if (isChecked) {
      continue
    } else if (section === 'focus') {
      if (doc.focus === '') doc.focus = body
    } else if (bullet) {
      doc[section].push(body)
    }
  }
  doc.plan = norm(build(planEntries))
  return doc
}

function planLines(nodes: readonly Node[], depth: number, out: string[]): void {
  for (const n of nodes) {
    out.push(`${'  '.repeat(depth)}- [${n.isDone ? 'x' : ' '}] ${n.text}`)
    planLines(n.children, depth + 1, out)
  }
}

export function serialise(doc: Doc, eol: Eol): string {
  const lines: string[] = [H_TITLE, '', H_FOCUS]
  if (doc.focus !== '') lines.push(doc.focus.startsWith('[') ? `- [ ] ${doc.focus}` : `- ${doc.focus}`)
  lines.push('', H_PLAN)
  planLines(doc.plan, 0, lines)
  lines.push('', H_DECISIONS)
  for (const t of doc.decisions) lines.push(`- [ ] ${t}`)
  lines.push('', H_DEFERRED)
  for (const t of doc.deferred) lines.push(`- [ ] ${t}`)
  return lines.join(eol) + eol
}

// ------------------------------------------------------------------ mutations

// ---------------------------------------------------------------- history

// Doc.history carries the lines made during one mutation (and a legacy "## 지난 기록" section read
// from an old list file) to the writer, which appends them to the history file. The list file has
// no such section any more.
const HISTORY_MAX = 200

// 'YYYY-MM-DD HH:mm' in the given Date's local time.
export const stampOf = (d: Date): string => {
  const p = (n: number): string => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

// Appends lines to the pending record, oldest dropped past the cap.
export function pushHistory(doc: Doc, texts: readonly string[], at: string): Doc {
  const add = texts.map(oneLine).filter(t => t !== '').map(text => ({ at, text }))
  return add.length === 0 ? doc : { ...doc, history: [...doc.history, ...add].slice(-HISTORY_MAX) }
}

// ---- the history file: OPEN_ITEMS/history/<same name as the session list>.md

export const HISTORY_DIR = 'history'
const H_HISTORY_FILE = '# 지난 기록'
const HISTORY_FILE_MAX = 1000

export function parseHistory(raw: string): HistoryEntry[] {
  const out: HistoryEntry[] = []
  for (const line of raw.split(/\r?\n/)) {
    const h = /^\s*[-*+]\s+(?:\[([^\]]*)\]\s*)?(.*)$/.exec(line)
    const text = oneLine(h?.[2] ?? '')
    if (h && text !== '') out.push({ at: oneLine(h[1] ?? ''), text })
  }
  return out
}

// The history file's new text: the old lines, then `add`; past the cap the oldest lines go.
// The file is read and rewritten whole ($.fs has no append); 1000 short lines stay small.
export function mergeHistoryFile(raw: string | undefined, add: readonly HistoryEntry[], eol: Eol): string {
  const all = [...parseHistory(raw ?? ''), ...add].slice(-HISTORY_FILE_MAX)
  return [H_HISTORY_FILE, ...all.map(h => `- [${h.at}] ${h.text}`)].join(eol) + eol
}

// The line `show` and /open-items end with: how many records and where.
export const historyLine = (count: number, relPath: string): string | null =>
  count > 0 ? `지난 기록 ${count}건 → ${relPath}` : null

// Plan nodes (any depth) of `old` whose text path is not in `kept`, as history lines.
function lostNodes(old: readonly Node[], kept: ReadonlySet<string>, prefix: string[], out: string[]): void {
  for (const n of old) {
    const p = [...prefix, n.text]
    if (!kept.has(keyOf(p))) out.push(`${n.isDone ? '완료 단계' : '빠진 단계'}: ${p.join(SEP)}`)
    lostNodes(n.children, kept, p, out)
  }
}

function pathKeys(nodes: readonly Node[], prefix: string[], out: Set<string>): Set<string> {
  for (const n of nodes) {
    const p = [...prefix, n.text]
    out.add(keyOf(p))
    pathKeys(n.children, p, out)
  }
  return out
}

// A finished agent's done steps as one compact record line; null when it finished none.
export function agentSummary(label: string, doc: Doc): string | null {
  const done: string[] = []
  const walk = (list: readonly Node[]): void => {
    for (const n of list) {
      if (n.children.length > 0) walk(n.children)
      else if (n.isDone) done.push(n.text)
    }
  }
  walk(doc.plan)
  return done.length === 0 ? null : cut(`에이전트 ${oneLine(label)}: ${done.join(', ')}`, 200)
}

export const setFocus = (doc: Doc, text: string): Doc => ({ ...doc, focus: oneLine(text) })

// "a\n  b\nc" -> tree. Indent is the hierarchy. The only marker is a bullet followed by a
// checkbox ("- [ ] a", "* [x] a", "+ [X] a"); any other leading "-", "+", "*" or "[x]" is text.
export function parseOutline(outline: string): Node[] {
  const entries: Entry[] = []
  for (const line of outline.split(/\r?\n/)) {
    const m = /^(\s*)(?:[-*+]\s+\[([ xX])\](?:\s+|$))?(.*)$/.exec(line)
    const body = oneLine(m?.[3] ?? '')
    if (body === '') continue
    entries.push({
      indent: indentOf(m?.[1] ?? ''),
      text: body,
      isChecked: m?.[2] === 'x' || m?.[2] === 'X',
    })
  }
  return build(entries)
}

const keyOf = (path: readonly string[]): string => path.join('\u0001')

function doneKeys(nodes: readonly Node[], prefix: string[], out: Set<string>): Set<string> {
  for (const n of nodes) {
    const p = [...prefix, n.text]
    if (n.isDone) out.add(keyOf(p))
    doneKeys(n.children, p, out)
  }
  return out
}

function restoreDone(nodes: Node[], prefix: string[], keys: ReadonlySet<string>): void {
  for (const n of nodes) {
    const p = [...prefix, n.text]
    if (n.children.length === 0 && keys.has(keyOf(p))) n.isDone = true
    restoreDone(n.children, p, keys)
  }
}

// Replaces the whole plan; a node whose full path text is unchanged keeps its done state.
export function setPlan(doc: Doc, outline: string, at = ''): Doc {
  const keep = doneKeys(doc.plan, [], new Set())
  const tree = parseOutline(outline)
  restoreDone(tree, [], keep)
  // Old steps absent from the new plan go to the record (done as done, the rest as dropped).
  const lost: string[] = []
  lostNodes(doc.plan, pathKeys(tree, [], new Set()), [], lost)
  const more = lost.length > 30 ? [`… 빠진 단계 ${lost.length - 30}개 더`] : []
  return pushHistory({ ...doc, plan: norm(tree) }, [...lost.slice(0, 30), ...more], at)
}

// Lines of "<id>: text" (appended under that node; the colon is followed by a space, so "10:30 x"
// is plain text) or "text" (top level).
export function addNodes(doc: Doc, spec: string): { doc: Doc; errors: string[] } {
  const errors: string[] = []
  const plan = cloneTree(doc.plan)
  for (const raw of spec.split(/\r?\n/)) {
    const line = oneLine(raw)
    if (line === '') continue
    const m = /^(\d+(?:\.\d+)*)\s*:\s+(.+)$/.exec(line)
    const text = m ? (m[2] as string) : line
    let siblings = plan
    if (m) {
      const at = nodeAt(plan, m[1] as string)
      if (!at) {
        errors.push(`add ${m[1]}번 없음`)
        continue
      }
      siblings = (at.list[at.index] as Node).children
    }
    siblings.push({ text, isDone: false, children: [] })
  }
  return { doc: { ...doc, plan: norm(plan) }, errors }
}

const tokens = (s: string): string[] => s.split(/[\s,]+/).filter(Boolean)

// Marks nodes done by id ("1.1 3"); a parent takes its whole subtree with it.
export function markDone(doc: Doc, ids: string): { doc: Doc; errors: string[] } {
  const errors: string[] = []
  const plan = cloneTree(doc.plan)
  for (const id of tokens(ids)) {
    const at = nodeAt(plan, id)
    if (!at) {
      errors.push(`done ${id}번 없음`)
      continue
    }
    at.list[at.index] = setAllDone(at.list[at.index] as Node)
  }
  return { doc: { ...doc, plan: norm(plan) }, errors }
}

// Removes plan steps by id ("3.3 3.5"); a parent takes its whole subtree with it. Ids are read
// against the plan as it is now, before anything is removed. Each removed step goes to the record.
export function removeNodes(doc: Doc, ids: string, at = ''): { doc: Doc; errors: string[] } {
  const errors: string[] = []
  const plan = cloneTree(doc.plan)
  const gone = new Set<Node>()
  for (const id of tokens(ids)) {
    const at2 = nodeAt(plan, id)
    if (!at2) errors.push(`remove ${id}번 없음`)
    else gone.add(at2.list[at2.index] as Node)
  }
  const lost: string[] = []
  const walk = (nodes: readonly Node[], prefix: string[], isGone: boolean): void => {
    for (const n of nodes) {
      const p = [...prefix, n.text]
      const g = isGone || gone.has(n)
      if (g) lost.push(`${n.isDone ? '완료 단계' : '빠진 단계'}: ${p.join(SEP)}`)
      walk(n.children, p, g)
    }
  }
  walk(plan, [], false)
  const keep = (nodes: readonly Node[]): Node[] => nodes.filter(n => !gone.has(n)).map(n => ({ ...n, children: keep(n.children) }))
  const more = lost.length > 30 ? [`… 빠진 단계 ${lost.length - 30}개 더`] : []
  const next = pushHistory({ ...doc, plan: norm(keep(plan)) }, [...lost.slice(0, 30), ...more], at)
  return { doc: next, errors }
}

// Removes the 1-based entries named in `ids` from a list (indices as the model last saw them).
// A line may carry a note after a colon ("1: 예, 푸시 뒤"); several lines or numbers are fine.
function removeIndexes(
  list: readonly string[],
  ids: string,
  label: string,
): { list: string[]; errors: string[]; taken: { text: string; note: string }[] } {
  const errors: string[] = []
  const drop = new Map<number, string>()
  const take = (t: string, note: string): void => {
    const n = Number(t)
    if (!Number.isInteger(n) || n < 1 || n > list.length) errors.push(`${label} ${t}번 없음`)
    else drop.set(n - 1, note)
  }
  for (const line of ids.split(/\r?\n/)) {
    const m = /^\s*(\d+)\s*[:：]\s*(.*)$/.exec(line)
    if (m) take(m[1] as string, oneLine(m[2] ?? ''))
    else for (const t of tokens(line)) take(t, '')
  }
  const taken = [...drop.keys()].sort((a, b) => a - b).map(i => ({ text: list[i] as string, note: drop.get(i) as string }))
  return { list: list.filter((_, i) => !drop.has(i)), errors, taken }
}

export function addDecision(doc: Doc, text: string): { doc: Doc; isAdded: boolean } {
  const t = oneLine(text)
  if (t === '' || doc.decisions.includes(t)) return { doc, isAdded: false }
  return { doc: { ...doc, decisions: [...doc.decisions, t] }, isAdded: true }
}

export function removeExact(doc: Doc, texts: readonly string[], at = '', answers: Readonly<Record<string, string>> = {}): Doc {
  const drop = new Set(texts.map(oneLine))
  const gone = doc.decisions.filter(t => drop.has(t))
  const next = { ...doc, decisions: doc.decisions.filter(t => !drop.has(t)) }
  return pushHistory(next, gone.map(t => decided(t, oneLine(answers[t] ?? ''))), at)
}

const decided = (q: string, answer: string): string => `결정 답함: ${q}${answer === '' ? '' : ` → ${answer}`}`

// ------------------------------------------------- changes made by the person

// One thing the person changed by hand in the pane; the model hears it once.
export type Change = { kind: 'done' | 'undone' | 'answered' | 'dropped'; text: string }

// Finds a plan node by its text path (first sibling with that text at each level).
function findByPath(plan: Node[], path: readonly string[]): { list: Node[]; index: number; id: string } | undefined {
  let list = plan
  const ids: number[] = []
  for (let k = 0; k < path.length; k++) {
    const i = list.findIndex(n => n.text === path[k])
    if (i < 0) return undefined
    ids.push(i + 1)
    if (k === path.length - 1) return { list, index: i, id: ids.join('.') }
    list = (list[i] as Node).children
  }
  return undefined
}

// The person's check: a parent takes its whole subtree, either way; a leaf may be unchecked.
// A node already in that state (or gone) changes nothing and reports no change.
export function setDoneAt(doc: Doc, path: readonly string[], isDone: boolean): { doc: Doc; change?: Change } {
  const plan = cloneTree(doc.plan)
  const at = findByPath(plan, path)
  if (!at) return { doc }
  const node = at.list[at.index] as Node
  if (node.isDone === isDone) return { doc }
  at.list[at.index] = setAllTo(node, isDone)
  return { doc: { ...doc, plan: norm(plan) }, change: { kind: isDone ? 'done' : 'undone', text: `${at.id} ${node.text}` } }
}

// The person's press on a decision or a deferred row: removes it (same as answered / undefer).
export function resolveRow(doc: Doc, list: 'decisions' | 'deferred', text: string, at = ''): { doc: Doc; change?: Change } {
  if (!doc[list].includes(text)) return { doc }
  return {
    doc: pushHistory({ ...doc, [list]: doc[list].filter(t => t !== text) }, [`사용자가 지움(${list === 'decisions' ? '결정' : '미룬 일'}): ${text}`], at),
    change: { kind: list === 'decisions' ? 'answered' : 'dropped', text },
  }
}

// Adds a change; the opposite of one already pending on the same text cancels it out.
export function pushChange(list: readonly Change[], c: Change): Change[] {
  const opposite: Record<Change['kind'], Change['kind'] | undefined> = {
    done: 'undone',
    undone: 'done',
    answered: undefined,
    dropped: undefined,
  }
  const o = opposite[c.kind]
  if (o !== undefined && list.some(x => x.kind === o && x.text === c.text)) {
    return list.filter(x => !(x.kind === o && x.text === c.text))
  }
  return list.some(x => x.kind === c.kind && x.text === c.text) ? [...list] : [...list, c]
}

const CHANGE_LABEL: Record<Change['kind'], string> = {
  done: '사용자가 직접 완료 표시',
  undone: '사용자가 완료 해제',
  answered: '사용자가 직접 결정 대기에서 지움',
  dropped: '사용자가 직접 미룬 일에서 지움',
}

// One line for the model naming what the person changed; at most `cap` names per kind.
export function changesLine(list: readonly Change[], cap = 3): string | null {
  const parts: string[] = []
  for (const kind of ['done', 'undone', 'answered', 'dropped'] as const) {
    const names = list.filter(c => c.kind === kind).map(c => cut(c.text, 40))
    if (names.length === 0) continue
    const more = names.length > cap ? ` (+${names.length - cap})` : ''
    parts.push(`${CHANGE_LABEL[kind]}: ${names.slice(0, cap).join(', ')}${more}`)
  }
  return parts.length === 0 ? null : parts.join(' / ')
}

const lines = (s: string): string[] => s.split(/\r?\n/).map(oneLine).filter(Boolean)

export type Input = {
  focus?: string
  plan?: string
  add?: string
  done?: string
  ask?: string
  answered?: string
  defer?: string
  remove?: string
  undefer?: string
  drop?: string // old name: answered with a hint, never applied
  adopt?: string
  show?: boolean
}

export const DROP_RENAMED = 'drop은 이름이 바뀌었습니다 — 계획 단계는 remove, 미룬 일은 undefer'

export const isWrite = (i: Input): boolean =>
  (['focus', 'plan', 'add', 'done', 'remove', 'ask', 'answered', 'undefer', 'defer', 'drop'] as const).some(
    k => typeof i[k] === 'string',
  )

// One combined call. Order: focus, plan, add, done, remove, answered, undefer, ask, defer.
// done/remove numbers are the plan's after plan/add, before anything is removed; answered/undefer numbers are the indices the model saw before this call.
export function applyInput(start: Doc, input: Input, at = ''): { doc: Doc; errors: string[] } {
  let doc = start
  const errors: string[] = []
  if (typeof input.focus === 'string') doc = setFocus(doc, input.focus)
  if (typeof input.plan === 'string') doc = setPlan(doc, input.plan, at)
  if (typeof input.add === 'string') {
    const r = addNodes(doc, input.add)
    doc = r.doc
    errors.push(...r.errors)
  }
  if (typeof input.done === 'string') {
    const r = markDone(doc, input.done)
    doc = r.doc
    errors.push(...r.errors)
  }
  if (typeof input.remove === 'string') {
    const r = removeNodes(doc, input.remove, at)
    doc = r.doc
    errors.push(...r.errors)
  }
  if (typeof input.answered === 'string') {
    const r = removeIndexes(doc.decisions, input.answered, 'answered')
    doc = pushHistory({ ...doc, decisions: r.list }, r.taken.map(t => decided(t.text, t.note)), at)
    errors.push(...r.errors)
  }
  if (typeof input.undefer === 'string') {
    const r = removeIndexes(doc.deferred, input.undefer, 'undefer')
    doc = pushHistory({ ...doc, deferred: r.list }, r.taken.map(t => `미룬 일 뺌: ${t.text}${t.note === '' ? '' : ` → ${t.note}`}`), at)
    errors.push(...r.errors)
  }
  if (typeof input.drop === 'string') errors.push(DROP_RENAMED)
  if (typeof input.ask === 'string') for (const q of lines(input.ask)) doc = addDecision(doc, q).doc
  if (typeof input.defer === 'string') {
    for (const t of lines(input.defer)) if (!doc.deferred.includes(t)) doc = { ...doc, deferred: [...doc.deferred, t] }
  }
  return { doc, errors }
}

// ----------------------------------------------------------------- text out

// The default one-line tool result.
export function summary(doc: Doc, errors: readonly string[] = []): string {
  const p = progress(doc)
  const cur = current(doc)
  const parts: string[] = []
  if (p.total > 0) {
    parts.push(cur ? `진행 ${p.done}/${p.total} ▸ ${cur.id} ${cur.path[cur.path.length - 1]}` : `진행 ${p.done}/${p.total} 완료`)
  }
  parts.push(`결정 ${doc.decisions.length}`, `미룸 ${doc.deferred.length}`)
  if (errors.length > 0) parts.push(`오류: ${errors.join(', ')}`)
  return parts.join(' | ')
}

function treeText(nodes: readonly Node[], prefix: number[], out: string[]): void {
  nodes.forEach((n, i) => {
    const ids = [...prefix, i + 1]
    const kids = leafStats([n])
    const count = n.children.length > 0 ? ` (${kids.done}/${kids.total})` : ''
    out.push(`${'  '.repeat(prefix.length + 1)}${ids.join('.')} ${n.isDone ? '✔' : '☐'} ${n.text}${count}`)
    treeText(n.children, ids, out)
  })
}

// Full list as text, for `show` and for /open-items.
export function formatList(doc: Doc): string {
  const out = [`지금 하던 일: ${doc.focus === '' ? '(없음)' : doc.focus}`]
  const p = progress(doc)
  out.push(p.total === 0 ? '계획 없음' : `계획 진행 ${p.done}/${p.total}`)
  treeText(doc.plan, [], out)
  out.push(`사용자 결정 대기 ${doc.decisions.length}건`)
  doc.decisions.forEach((t, i) => out.push(`  ${i + 1}. ${t}`))
  out.push(`미룬 일 ${doc.deferred.length}건`)
  doc.deferred.forEach((t, i) => out.push(`  ${i + 1}. ${t}`))
  return out.join('\n')
}

// At most 3 lines for the model: focus, progress with current path, first decision.
// Null when nothing is open (a deferred-only list adds nothing here).
export function reminder(doc: Doc): string | null {
  const out: string[] = []
  if (doc.focus !== '') out.push(`하던 일: ${cut(doc.focus, 100)}`)
  const cur = current(doc)
  if (cur) {
    const p = progress(doc)
    out.push(`진행 ${p.done}/${p.total} ▸ ${cut(cur.path.join(SEP), 100)}`)
  }
  if (doc.decisions.length > 0) {
    const more = doc.decisions.length > 1 ? ` (+${doc.decisions.length - 1})` : ''
    out.push(`결정 대기 ${doc.decisions.length}건: ${cut(doc.decisions[0] as string, 80)}${more}`)
  }
  if (out.length === 0) return null
  out[0] = `[미결] ${out[0]}`
  return out.slice(0, 3).join('\n')
}

const cut = (s: string, n: number): string => (s.length > n ? `${s.slice(0, n - 1)}…` : s)

// ------------------------------------------------- mirror of the built-in task list

// First node with this text, depth first.
function findByText(plan: Node[], text: string): { list: Node[]; index: number } | undefined {
  for (let i = 0; i < plan.length; i++) {
    const n = plan[i] as Node
    if (n.text === text) return { list: plan, index: i }
    const hit = findByText(n.children, text)
    if (hit) return hit
  }
  return undefined
}

// A task appears as a top-level step unless a step with that text exists (then it is not ours).
export function mirrorAdd(doc: Doc, subject: string): { doc: Doc; isOwn: boolean } {
  const text = oneLine(subject)
  if (text === '' || findByText(doc.plan, text)) return { doc, isOwn: false }
  return { doc: { ...doc, plan: norm([...cloneTree(doc.plan), { text, isDone: false, children: [] }]) }, isOwn: true }
}

// A completed task marks the matching step (and its substeps) done.
export function mirrorDone(doc: Doc, text: string): Doc {
  const plan = cloneTree(doc.plan)
  const at = findByText(plan, text)
  if (!at) return doc
  at.list[at.index] = setAllTo(at.list[at.index] as Node, true)
  return { ...doc, plan: norm(plan) }
}

// A deleted task removes only a step this mirror created and nobody added substeps to.
export function mirrorRemove(doc: Doc, text: string): Doc {
  const plan = cloneTree(doc.plan)
  const at = findByText(plan, text)
  if (!at || (at.list[at.index] as Node).children.length > 0) return doc
  at.list.splice(at.index, 1)
  return { ...doc, plan: norm(plan) }
}

// TodoWrite: each item is added if missing and marked done if completed; never a replace.
export function mirrorTodos(doc: Doc, todos: readonly { content: string; status: string }[]): Doc {
  let d = doc
  for (const t of todos) {
    d = mirrorAdd(d, t.content).doc
    if (t.status === 'completed') d = mirrorDone(d, oneLine(t.content))
  }
  return d
}

// ------------------------------------------------------------- plan gate

// Whether the plan still has an unfinished step (an empty plan or all leaves done: no).
export const hasOpenStep = (d: Doc): boolean => current(d) !== undefined

// What the model reads when an edit or an agent call is refused.
export const GATE_DENY = '계획에 열린 단계가 없습니다. 먼저 open_items의 plan(또는 add)으로 지금 할 일을 올린 뒤 다시 시도하세요.'

// Slash-separated, `.` and `..` resolved, no trailing slash; case folded when the path
// carries a drive letter (Windows paths compare without case).
export function normPath(p: string): string {
  const s = p.trim().split('\\').join('/')
  const isWin = /^[A-Za-z]:(\/|$)/.test(s)
  const lead = s.startsWith('//') ? '//' : s.startsWith('/') ? '/' : ''
  const out: string[] = []
  for (const seg of s.split('/')) {
    if (seg === '' || seg === '.') continue
    if (seg === '..' && out.length > 0 && out[out.length - 1] !== '..') out.pop()
    else out.push(seg)
  }
  const joined = lead + out.join('/')
  return isWin ? joined.toLowerCase() : joined
}

const under = (path: string, dir: string): boolean => path === dir || path.startsWith(`${dir}/`)

// Whether a call is subject to the gate: no path (an agent call) always; a file only when it
// lies inside the session root and not inside OPEN_ITEMS/ (temp, memory, scratch are free).
// A relative path counts as inside the root.
export function isGated(path: string | undefined, root: string): boolean {
  if (path === undefined) return true
  const isAbs = /^([A-Za-z]:)?[\\/]/.test(path.trim())
  const p = normPath(isAbs ? path : `${root}/${path}`)
  return under(p, normPath(root)) && !under(p, normPath(`${root}/${DIR}`))
}

// ------------------------------------------------------------- pane rows

export type PaneLine = {
  depth: number
  text: string // `${mark} ${label}`
  kind: 'done' | 'next' | 'todo' | 'collapsed'
  mark: string
  label: string
  path: string[] // text path of the plan node; empty for the folded-steps row
  isDone: boolean
  isParent: boolean
  isOpen: boolean // for a parent, and for the folded-steps row
}

// The person's open/close choices, keyed by `pathKey(text path)` (FOLD_KEY: the folded steps).
export type OpenMap = Readonly<Record<string, boolean>>
export const pathKey = keyOf
export const FOLD_KEY = 'fold'
export const agentOpenKey = (agentId: string): string => `\u0003${agentId}`

// After the person's check on `path`, the open map that keeps that row on screen: a branch that
// closes by itself on completion, or a done step that would fold away, stays shown for them.
export function keepVisible(doc: Doc, open: OpenMap, path: readonly string[]): OpenMap {
  if (!findByPath(cloneTree(doc.plan), path)) return open
  const isShown = (o: OpenMap): boolean =>
    paneLines(doc, 3, o).some(l => l.kind !== 'collapsed' && l.path.length === path.length && l.path.every((t, i) => t === path[i]))
  if (isShown(open)) return open
  let o: Record<string, boolean> = { ...open }
  for (let i = 1; i < path.length; i++) o[keyOf(path.slice(0, i))] = true
  if (!isShown(o)) o = { ...o, [FOLD_KEY]: true }
  return o
}

// The pane's plan lines. A fully done parent is one dim line; the parent holding
// the current leaf is expanded; other parents are one line with their leaf count;
// `open` overrides that default per parent. Older done top-level steps beyond the
// last `keepDone` fold into one line, which `open[FOLD_KEY]` unfolds.
export function paneLines(doc: Doc, keepDone = 3, open: OpenMap = {}): PaneLine[] {
  const cur = current(doc)
  const out: PaneLine[] = []
  const hasCurrent = (ids: number[]): boolean => {
    if (!cur) return false
    const id = ids.join('.')
    return cur.id === id || cur.id.startsWith(`${id}.`)
  }
  const emit = (n: Node, ids: number[], depth: number, path: string[]): void => {
    const s = leafStats([n])
    if (n.children.length === 0) {
      const isNext = cur?.id === ids.join('.')
      const mark = n.isDone ? '✔' : isNext ? '▸' : '☐'
      out.push({
        depth,
        text: `${mark} ${n.text}`,
        kind: n.isDone ? 'done' : isNext ? 'next' : 'todo',
        mark,
        label: n.text,
        path,
        isDone: n.isDone,
        isParent: false,
        isOpen: false,
      })
      return
    }
    const label = `${n.text} (${s.done}/${s.total})`
    const mark = n.isDone ? '✔' : '☐'
    const isOpen = open[keyOf(path)] ?? hasCurrent(ids)
    out.push({ depth, text: `${mark} ${label}`, kind: n.isDone ? 'done' : 'todo', mark, label, path, isDone: n.isDone, isParent: true, isOpen })
    if (isOpen) n.children.forEach((c, i) => emit(c, [...ids, i + 1], depth + 1, [...path, c.text]))
  }
  const doneTop: number[] = []
  doc.plan.forEach((n, i) => {
    if (n.isDone) doneTop.push(i)
  })
  const folded = Math.max(0, doneTop.length - keepDone)
  const unfolded = open[FOLD_KEY] === true
  const kept = new Set(unfolded ? doneTop : doneTop.slice(folded))
  if (folded > 0) {
    const label = `… 완료 ${folded}단계`
    out.push({ depth: 0, text: label, kind: 'collapsed', mark: '…', label, path: [], isDone: true, isParent: false, isOpen: unfolded })
  }
  doc.plan.forEach((n, i) => {
    if (n.isDone && !kept.has(i)) return
    emit(n, [i + 1], 0, [n.text])
  })
  return out
}

export function bar(done: number, total: number, width = 10): string {
  const filled = total === 0 ? 0 : Math.round((done / total) * width)
  return '█'.repeat(filled) + '░'.repeat(width - filled)
}

// ------------------------------------------------------------- band layout

// Terminal cells of a string: CJK and other wide characters count two.
export function cells(s: string): number {
  let n = 0
  for (const ch of s) {
    const c = ch.codePointAt(0) ?? 0
    n += c >= 0x1100 && (c <= 0x115f || (c >= 0x2e80 && c <= 0xa4cf) || (c >= 0xac00 && c <= 0xd7a3) || (c >= 0xf900 && c <= 0xfaff) || (c >= 0xff00 && c <= 0xff60) || c >= 0x1f300) ? 2 : 1
  }
  return n
}

export function fit(s: string, max: number): string {
  if (cells(s) <= max) return s
  let out = ''
  for (const ch of s) {
    if (cells(out + ch) > Math.max(1, max - 1)) break
    out += ch
  }
  return out + '…'
}

// Shortens a path "a › b › c" to fit: whole, then "… › c", then c cut.
export function fitPath(path: readonly string[], max: number): string {
  const whole = path.join(SEP)
  if (cells(whole) <= max) return whole
  const leaf = path[path.length - 1] ?? ''
  const tail = path.length > 1 ? `…${SEP}${leaf}` : leaf
  return cells(tail) <= max ? tail : fit(leaf, max)
}

export type BandParts = {
  focus: string // "" when absent
  plan: string // "" when absent: "진행 4/9 ▸ 요리하기 › 레시피 확인하기"
  decisions: string // never cut
  deferred: string
}

// Lays the band line out in `columns` cells: focus and the current path are
// cut first, then the deferred count is dropped; the decisions count is never cut.
export function bandParts(doc: Doc, columns: number): BandParts {
  const FOCUS = '하던 일: '
  const SEPR = ' │ '
  const cur = current(doc)
  const p = progress(doc)
  const decisions = doc.decisions.length > 0 ? `결정 대기 ${doc.decisions.length}건` : ''
  let deferred = doc.deferred.length > 0 ? `미룬 일 ${doc.deferred.length}건` : ''
  const planHead = cur ? `진행 ${p.done}/${p.total}` : ''
  const nextLabel = cur ? ' ▸ ' : ''

  const fixed = (withDeferred: boolean): number => {
    const lead =
      (doc.focus !== '' ? cells(FOCUS) : 0) +
      (doc.focus !== '' && cur ? 2 : 0) +
      (cur ? cells(planHead) + cells(nextLabel) : 0)
    let n = lead
    if (decisions !== '') n += (lead > 0 ? cells(SEPR) : 0) + cells(decisions)
    if (withDeferred && deferred !== '') n += (n > 0 ? cells(SEPR) : 0) + cells(deferred)
    return n
  }

  let room = columns - fixed(true) - 1
  const need = (doc.focus !== '' ? 4 : 0) + (cur ? 4 : 0)
  if (room < need) {
    deferred = ''
    room = columns - fixed(false) - 1
  }
  room = Math.max(room, 0)

  let focus = doc.focus
  let path = ''
  if (focus !== '' && cur) {
    const f = Math.min(cells(focus), Math.max(3, Math.floor(room / 2)))
    focus = fit(focus, f)
    path = fitPath(cur.path, Math.max(3, room - cells(focus)))
  } else if (focus !== '') {
    focus = fit(focus, Math.max(3, room))
  } else if (cur) {
    path = fitPath(cur.path, Math.max(3, room))
  }

  return {
    focus: focus === '' ? '' : `${FOCUS}${focus}`,
    plan: cur ? `${planHead}${nextLabel}${path}` : '',
    decisions,
    deferred,
  }
}

// ------------------------------------------------------- per-session files

export const DIR = 'OPEN_ITEMS'
export const LEGACY_STEM = 'OPEN_ITEMS'

export const idPrefix = (id: string): string => id.slice(0, 8)

// A subagent's own list: OPEN_ITEMS/agents/<session id8>-<agent id>.md. It sits in a sub-folder, so
// the listing of other sessions' lists (and adopt) never sees it.
export const AGENT_DIR = 'agents'
export const safeId = (id: string): string => id.replace(/[^A-Za-z0-9_-]/g, '_')
export const agentFileName = (sessionId: string, agentId: string): string => `${idPrefix(sessionId)}-${safeId(agentId)}.md`
export const isSessionAgentFile = (name: string, sessionId: string): boolean =>
  name.startsWith(`${idPrefix(sessionId)}-`) && name.endsWith('.md')
export const agentIdOfFile = (name: string, sessionId: string): string => name.slice(idPrefix(sessionId).length + 1, -3)

// Session end reasons after which this session's agent lists are cleared; resume and `other`
// (a -p run, a signal: the session may be picked up again) keep them.
export const isFinalEnd = (reason: string): boolean => reason === 'clear' || reason === 'logout' || reason === 'prompt_input_exit'

const pad2 = (n: number): string => String(n).padStart(2, '0')

// `<YYYY-MM-DD>-<first 8 chars of the id>.md`, date in the given Date's local time.
export const sessionFileName = (date: Date, id: string): string =>
  `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}-${idPrefix(id)}.md`

export const isAdopted = (name: string): boolean => name.endsWith('.adopted.md')

export const stemOf = (name: string): string => name.replace(/\.md$/, '')

// This session's file among the names, found by its id suffix (the date may be old).
export function findOwnFile(names: readonly string[], id: string): string | undefined {
  const suffix = `-${idPrefix(id)}.md`
  return names.filter(n => n.endsWith(suffix) && !isAdopted(n)).sort()[0]
}

// Whether a list still has work: an undone leaf, a decision, or a deferred item.
export const hasOpen = (d: Doc): boolean =>
  current(d) !== undefined || d.decisions.length > 0 || d.deferred.length > 0

export type OtherList = { stem: string; doc: Doc }

// Other sessions' lists with open items: no .adopted.md, newest file name first
// (the old root file last), at most `max`. `total` counts all that qualify.
export function pickOthers(
  lists: readonly OtherList[],
  max = 3,
): { shown: OtherList[]; total: number } {
  const open = lists.filter(l => hasOpen(l.doc) && !isAdopted(`${l.stem}.md`))
  const rank = (l: OtherList): number => (l.stem === LEGACY_STEM ? 1 : 0)
  open.sort((a, b) => rank(a) - rank(b) || (a.stem < b.stem ? 1 : a.stem > b.stem ? -1 : 0))
  return { shown: open.slice(0, max), total: open.length }
}

// One line for the model and for /open-items; null when nothing is on offer.
export function hintLine(lists: readonly OtherList[]): string | null {
  const { shown, total } = pickOthers(lists)
  if (total === 0) return null
  const items = shown.map(l => {
    const p = progress(l.doc)
    const bits: string[] = []
    if (p.total > 0) bits.push(`진행 ${p.done}/${p.total}`)
    if (l.doc.decisions.length > 0) bits.push(`결정 ${l.doc.decisions.length}`)
    if (l.doc.deferred.length > 0) bits.push(`미룸 ${l.doc.deferred.length}`)
    return `${l.stem} (${bits.join(', ')})`
  })
  const more = total > shown.length ? ` 외 ${total - shown.length}개` : ''
  return `이전 목록 ${total}개에 열린 항목이 있습니다: ${items.join(', ')}${more} — 이어받으려면 adopt`
}

// The adopt target: the exact stem or the 8-char id; never an adopted file.
export function resolveAdopt(stems: readonly string[], key: string): string | undefined {
  const k = key.trim().replace(/\.md$/, '')
  if (k === '') return undefined
  return stems.find(s => s === k) ?? stems.find(s => s.endsWith(`-${k}`) && k.length >= 4)
}

// ---- Turn-end check: a decision request in the final reply that was not recorded ----

// What the check remembers: this turn recorded a decision (tool `ask` or AskUserQuestion), and the
// question of a block that was issued and not yet reported on.
// `reports`: subagent reports that listed unverified items and are not yet dealt with (see unverifiedItems).
export type ReportNote = { label: string; count: number; items: string[]; isTold: boolean }
export type Check = { isRecorded: boolean; asked: string | null; reports: ReportNote[] }
export const CHECK_EMPTY: Check = { isRecorded: false, asked: null, reports: [] }
// A state value written before `reports` existed has none.
export const reportsOf = (c: { reports?: ReportNote[] }): ReportNote[] => c.reports ?? []

export const JUDGE_MODEL = 'haiku'
export const JUDGE_TAIL = 1500 // characters of the reply the judge sees
export const JUDGE_TIMEOUT_MS = 15000
export const JUDGE_MAX_TOKENS = 150

// Measured with haiku: 1 false positive in 54 negatives, no certain positive missed.
export const JUDGE_SYSTEM =
  'You judge one message that an AI assistant wrote to a user (usually Korean). ' +
  'Decide whether the assistant is, at the end of this message, stopped and waiting for the user: it has put to the user a question, a request for approval/confirmation, or a choice among options, and needs the answer before it can continue that item. The request can be anywhere in the message (for example a "decision needed" section followed by status notes).\n' +
  'needs_decision = true only for such a request the assistant is waiting on now.\n' +
  'needs_decision = false for: informational reports and explanations; rhetorical questions; the assistant continuing or proceeding anyway; passive availability or invitations to object ("tell me if you disagree", "말씀 주세요", "let me know when you decide", "이의 있으면 말씀해 주세요"); optional offers ("원하시면 …", "if you want I can …"); notes asking the user to check, run or test something later; questions the assistant says it will ask in a future step.\n' +
  'Reply with JSON only, no prose: {"needs_decision": true|false, "question": "<the pending question in at most 20 words, or empty>"}'

// Added to the system prompt only while decisions are pending; the measured text above stays as it was.
export const JUDGE_PENDING_NOTE =
  'The user message may also hold <pending_decisions>: questions the assistant has already put on its waiting list. ' +
  'If the assistant message only restates, summarises, lists or waits on decisions that are already in that list, needs_decision = false. ' +
  'If it asks the user something that is not covered by that list, needs_decision = true as above.'
export const PENDING_MAX = 10 // decisions shown to the judge
export const PENDING_CHARS = 120 // characters of each

export const judgeSystem = (pending: readonly string[]): string => (pending.length === 0 ? JUDGE_SYSTEM : `${JUDGE_SYSTEM}\n${JUDGE_PENDING_NOTE}`)

export function judgePrompt(reply: string, pending: readonly string[] = []): string {
  const msg = `<assistant_message>\n${reply.slice(-JUDGE_TAIL)}\n</assistant_message>`
  if (pending.length === 0) return msg
  const shown = pending.slice(0, PENDING_MAX).map(t => `- ${oneLine(t).slice(0, PENDING_CHARS)}`)
  const more = pending.length > PENDING_MAX ? [`- (+${pending.length - PENDING_MAX} more)`] : []
  return `<pending_decisions>\n${[...shown, ...more].join('\n')}\n</pending_decisions>\n${msg}`
}

// Whether the check should spend a model call: a main-thread stop that is not itself the
// continuation of a block, with a reply, and nothing recorded this turn.
export function shouldJudge(e: { agent_id?: string; stop_hook_active?: boolean; last_assistant_message?: string }, c: Check): boolean {
  if (e.agent_id !== undefined || e.stop_hook_active === true || c.isRecorded) return false
  return (e.last_assistant_message ?? '').trim() !== ''
}

// The judge's verdict from its reply text; null for anything unreadable or not a boolean.
export function parseVerdict(text: string): { needs: boolean; question: string } | null {
  const m = /\{[\s\S]*\}/.exec(text)
  if (m === null) return null
  try {
    const v: unknown = JSON.parse(m[0])
    if (typeof v !== 'object' || v === null) return null
    const o = v as Record<string, unknown>
    if (typeof o.needs_decision !== 'boolean') return null
    return { needs: o.needs_decision, question: typeof o.question === 'string' ? oneLine(o.question).slice(0, 150) : '' }
  } catch {
    return null
  }
}

export const blockMessage = (q: string): string =>
  `방금 답에 사용자 결정 요청이 있는데 결정 대기에 올리지 않았습니다: "${q}". open_items의 ask로 올린 뒤 끝내세요. 결정 요청이 아니면 그대로 끝내세요.`

// At the next prompt: the one line when the turn that was sent back still recorded nothing.
export const lateLine = (c: Check): string | null =>
  c.asked !== null && !c.isRecorded ? `[결정 대기 누락] 지난 답의 결정 요청이 결정 대기에 올라가지 않았습니다: "${c.asked}". open_items의 ask로 올리세요.` : null

// ---- Unverified items in a subagent's report ----

const UNVERIFIED = /^(unverified|not verified|확신하지 못하는 것|확인하지 못한 것|미확인|미검증)/i
const NO_ITEMS = /^(none|n\/a|nothing|없음|없습니다|해당 없음|해당 사항 없음)[.\s]*$/i
const HEADING = /^\s{0,3}#{1,6}\s/
const BOLD_LEAD = /^\s{0,3}(\*\*|__)\S.*(\*\*|__)[:：]?\s*$/
const RULE = /^\s*(-{3,}|\*{3,}|_{3,})\s*$/
const LIST_ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*\S)\s*$/

// The top-level list items under an "unverified" heading (or bold lead-in line) of a report, in order;
// [] when there is no such section, it has no list, or its only item says there is nothing.
export function unverifiedItems(text: string): string[] {
  const lines = text.split(/\r?\n/)
  const startOf = (l: string): boolean => {
    const m = /^\s{0,3}(#{1,6}\s+)?(\*\*|__)?\s*(\d+[.)]\s*)?(.*)$/.exec(l)
    if (m === null) return false
    const isHead = m[1] !== undefined
    const isBold = m[2] !== undefined && BOLD_LEAD.test(l)
    return (isHead || isBold) && UNVERIFIED.test((m[4] ?? '').replace(/^(\*\*|__)\s*/, ''))
  }
  const from = lines.findIndex(startOf)
  if (from < 0) return []
  const items: string[] = []
  let base = -1
  let isFence = false
  for (const l of lines.slice(from + 1)) {
    if (/^\s*```/.test(l)) {
      isFence = !isFence
      continue
    }
    if (isFence) continue
    if (HEADING.test(l) || BOLD_LEAD.test(l) || RULE.test(l)) break
    const m = LIST_ITEM.exec(l)
    if (m === null) continue
    const indent = (m[1] ?? '').length
    if (base < 0) base = indent
    if (indent <= base) items.push(oneLine((m[3] ?? '').replace(/\*\*|__/g, '')))
  }
  return items.every(i => NO_ITEMS.test(i)) ? [] : items
}

// A note for a report with unverified items; null when it has none.
export function reportNote(label: string, text: string): ReportNote | null {
  const items = unverifiedItems(text)
  return items.length === 0 ? null : { label, count: items.length, items: items.slice(0, 3).map(i => i.slice(0, 40)), isTold: false }
}

// One note per agent: a newer report of the same agent replaces its note.
export const addReport = (notes: readonly ReportNote[], n: ReportNote): ReportNote[] => [...notes.filter(x => x.label !== n.label), n]

const REPORT_TAIL = '항목마다 직접 확인하거나, 사용자에게 넘기거나, 감수한다고 적어 open_items에 올린 뒤 끝내세요.'

// The block text for notes not yet told (capped); '' when there is none.
export function reportMessage(notes: readonly ReportNote[]): string {
  const fresh = notes.filter(n => !n.isTold)
  const first = fresh[0]
  if (first === undefined) return ''
  if (fresh.length === 1) return `하위 에이전트 ${first.label}의 보고에 확인하지 못한 항목이 ${first.count}건 있습니다(${first.items.join(' / ')}…). ${REPORT_TAIL}`
  const parts = fresh.slice(0, 5).map(n => `${n.label} ${n.count}건(${n.items[0] ?? ''}…)`)
  const more = fresh.length > 5 ? ` 외 ${fresh.length - 5}명` : ''
  return `하위 에이전트 보고에 확인하지 못한 항목이 있습니다: ${parts.join(', ')}${more}. ${REPORT_TAIL}`
}

// At the next prompt: one line for notes that were blocked on and are still not on the list.
export function reportLateLine(notes: readonly ReportNote[]): string | null {
  const told = notes.filter(n => n.isTold)
  if (told.length === 0) return null
  return `[확인 못한 항목 미처리] 하위 에이전트 ${told.map(n => `${n.label} ${n.count}건`).join(', ')}의 확인하지 못한 항목이 목록에 오르지 않았습니다.`
}
