import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { OpenItemsAgents, OpenItemsChange, OpenItemsCheck, OpenItemsMirror, OpenItemsPane, OpenItemsTree, OpenItemsView } from '../types/index'
import {
  addDecision,
  agentFileName,
  agentIdOfFile,
  agentOpenKey,
  agentSummary,
  AGENT_DIR,
  applyInput,
  bandParts,
  bar,
  blockMessage,
  changesLine,
  CHECK_EMPTY,
  DIR,
  detectEol,
  EMPTY,
  emptyDoc,
  findOwnFile,
  FOLD_KEY,
  formatList,
  GATE_DENY,
  hasOpenStep,
  hintLine,
  historyLine,
  HISTORY_DIR,
  isAdopted,
  JUDGE_MAX_TOKENS,
  JUDGE_MODEL,
  judgeSystem,
  JUDGE_TIMEOUT_MS,
  judgePrompt,
  lateLine,
  addReport,
  reportLateLine,
  reportMessage,
  reportNote,
  reportsOf,
  isFinalEnd,
  isSessionAgentFile,
  isBlank,
  keepVisible,
  isGated,
  isEmpty,
  isWrite,
  mergeHistoryFile,
  mirrorAdd,
  mirrorDone,
  mirrorRemove,
  mirrorTodos,
  LEGACY_STEM,
  oneLine,
  paneLines,
  parse,
  parseVerdict,
  parseHistory,
  pathKey,
  currentText,
  progress,
  pushChange,
  pushHistory,
  reminder,
  removeExact,
  resolveAdopt,
  resolveRow,
  serialise,
  sessionFileName,
  shouldJudge,
  setDoneAt,
  stampOf,
  stemOf,
  summary,
} from './store'
import type { Change, Doc, Eol, HistoryEntry, Input, OtherList } from './store'

const LEGACY = `${LEGACY_STEM}.md`
const now = (): string => stampOf(new Date())
const TOOL = 'mcp__open-items__open_items'

// What the band draws from; a $.state write redraws the readers by itself.
const view = atom({ plugin: 'open-items', key: 'view' } as const, EMPTY as OpenItemsView)

const PANE = 'progress'
const PANE_TITLE = '진행 상황'
const pane = atom(
  { plugin: 'open-items', key: 'pane' } as const,
  { isPlaced: false, isDismissed: false, hasAutoOpened: false } as OpenItemsPane,
)

// The person's open/close choices (override the default per parent), session-long.
const tree = atom({ plugin: 'open-items', key: 'tree' } as const, { open: {} } as OpenItemsTree)

// What the person changed by hand since the last prompt; the next reminder names it, then it clears.
const changes = atom({ plugin: 'open-items', key: 'changes' } as const, [] as OpenItemsChange[])

// Why a call is refused, or null to let it run. Only the main thread is gated; any read
// error lets the call through, so a broken list file can never lock the session.
async function gateDeny($: Ctx, agentId: string | undefined, path: string | undefined): Promise<string | null> {
  if (agentId !== undefined) return null
  try {
    const cur = await load($)
    return isGated(path, cur.root) && !hasOpenStep(cur.doc) ? GATE_DENY : null
  } catch (err) {
    $.ui.log(`open-items: gate skipped: ${String(err)}`, { to: 'debug' })
    return null
  }
}

// The turn-end check's memory: in $.state, so a hot reload keeps it.
const check = atom({ plugin: 'open-items', key: 'check' } as const, CHECK_EMPTY as OpenItemsCheck)
const markRecorded = ($: Ctx): Promise<unknown> => update($, check, c => (c.isRecorded ? c : { ...c, isRecorded: true }))
// The PM put something on the board: unverified items of earlier reports are dealt with.
const clearReports = ($: Ctx): Promise<unknown> => update($, check, c => (reportsOf(c).length === 0 ? c : { ...c, reports: [] }))

// Subagents of this session: label (from agent.spawn) and the list they keep, for the pane.
const agents = atom({ plugin: 'open-items', key: 'agents' } as const, {} as OpenItemsAgents)

// Built-in task id -> the plan step mirrored from it.
const mirror = atom({ plugin: 'open-items', key: 'mirror' } as const, { tasks: {} } as OpenItemsMirror)

const DESCRIPTION = [
  '필드 여러 개를 한 호출에. adopt=이전 목록 id. plan=2칸 들여쓴 개요(글머리표 없이: 앞의 -·+·*는 글자), add="1: 항목"(1번 아래). 번호(공백 구분): done=끝낸 단계, remove=계획에서 뺄 단계, answered=답 받은 결정("1: 답"), undefer=미룬 일에서 뺄 것. defer=미룬 일 추가, show=전체.',
  '열린 단계가 없으면 Edit·Write·NotebookEdit·Agent는 거부됨. 여러 단계 일은 plan, 끝날 때마다 같은 턴에 done. 글로 사용자에게 물으면 ask, 답 받으면 answered(무응답≠동의). 딴 이야기 전 focus에 하던 일 기록, 끝나면 복귀.',
].join('\n')

const SCHEMA = {
  type: 'object',
  properties: {
    focus: { type: 'string' },
    plan: { type: 'string' },
    add: { type: 'string' },
    done: { type: 'string' },
    ask: { type: 'string' },
    answered: { type: 'string' },
    defer: { type: 'string' },
    remove: { type: 'string' },
    undefer: { type: 'string' },
    adopt: { type: 'string' },
    show: { type: 'boolean' },
  },
}

type Ctx = EngineInterface

type Loaded = { doc: Doc; eol: Eol; path: string; exists: boolean; root: string; id: string; ownName?: string }

// Given an agent id, the list is that subagent's own file; the main list is never touched.

const rootOf = async ($: Ctx): Promise<string> => (await $.session.root()).replace(/[\/]+$/, '')

// Names of the .md files in OPEN_ITEMS/ (adopted ones included).
async function listNames($: Ctx, root: string): Promise<string[]> {
  const dir = `${root}/${DIR}`
  if (!(await $.fs.exists(dir))) return []
  return (await $.fs.list(dir)).filter(e => e.kind === 'file' && e.name.endsWith('.md')).map(e => e.name)
}

// Re-reads the file every time; never caches between calls.
async function load($: Ctx, agentId?: string): Promise<Loaded> {
  const root = await rootOf($)
  const id = await $.session.id()
  if (agentId !== undefined) {
    const path = `${root}/${DIR}/${AGENT_DIR}/${agentFileName(id, agentId)}`
    if (await $.fs.exists(path)) {
      const raw = String(await $.fs.read(path))
      return { doc: parse(raw), eol: detectEol(raw), path, exists: true, root, id }
    }
    return { doc: emptyDoc(), eol: '\n', path, exists: false, root, id }
  }
  const ownName = findOwnFile(await listNames($, root), id)
  if (ownName !== undefined) {
    const path = `${root}/${DIR}/${ownName}`
    const raw = String(await $.fs.read(path))
    return { doc: parse(raw), eol: detectEol(raw), path, exists: true, root, id, ownName }
  }
  // New file: dated today (local), follows CLAUDE.md's line endings, else LF.
  const path = `${root}/${DIR}/${sessionFileName(new Date(), id)}`
  let eol: Eol = '\n'
  const claude = `${root}/CLAUDE.md`
  if (await $.fs.exists(claude)) eol = detectEol(String(await $.fs.read(claude)))
  return { doc: emptyDoc(), eol, path, exists: false, root, id }
}

// Other sessions' lists (and the old root file), read for the hint and for adopt.
async function otherLists($: Ctx, cur: Loaded): Promise<OtherList[]> {
  const out: OtherList[] = []
  for (const n of await listNames($, cur.root)) {
    if (n === cur.ownName || isAdopted(n)) continue
    try {
      out.push({ stem: stemOf(n), doc: parse(String(await $.fs.read(`${cur.root}/${DIR}/${n}`))) })
    } catch {
      // unreadable file: not offered
    }
  }
  const legacy = `${cur.root}/${LEGACY}`
  if (await $.fs.exists(legacy)) {
    try {
      out.push({ stem: LEGACY_STEM, doc: parse(String(await $.fs.read(legacy))) })
    } catch {
      // not offered
    }
  }
  return out
}

const sourcePath = (cur: Loaded, stem: string): string =>
  stem === LEGACY_STEM ? `${cur.root}/${LEGACY}` : `${cur.root}/${DIR}/${stem}.md`

// Sessions whose first prompt already carried the hint.
const hinted = new Set<string>()

// The live part of a doc: what the pane and the list file hold (history goes to its own file).
const live = (d: Doc): Doc => ({ ...d, history: [] })

// OPEN_ITEMS/history/<same name as this session's list>.md (the name a new list would get, before it exists).
async function historyPath($: Ctx, root: string, id: string): Promise<string> {
  const name = findOwnFile(await listNames($, root), id) ?? sessionFileName(new Date(), id)
  return `${root}/${DIR}/${HISTORY_DIR}/${name}`
}

async function appendHistory($: Ctx, root: string, id: string, add: readonly HistoryEntry[], eol: Eol): Promise<void> {
  if (add.length === 0) return
  const path = await historyPath($, root, id)
  const raw = (await $.fs.exists(path)) ? String(await $.fs.read(path)) : undefined
  await $.fs.write(path, mergeHistoryFile(raw, add, raw === undefined ? eol : detectEol(raw)))
}

// One write at a time, so the tool and the AskUserQuestion hook never interleave.
let lock: Promise<unknown> = Promise.resolve()

function mutate<T>($: Ctx, fn: (doc: Doc) => { doc: Doc; out: T }, agentId?: string): Promise<T> {
  const run = lock.then(async () => {
    const cur = await load($, agentId)
    const { doc: made, out } = fn(cur.doc)
    const doc = live(made)
    // The lines made now, and a legacy "지난 기록" section of an old file, go to the history file first:
    // if that fails nothing else is written. An agent's lines go to the main session's file, tagged.
    const label = agentId === undefined ? '' : ((await read($, agents))[agentId]?.label ?? agentId.slice(0, 6))
    await appendHistory($, cur.root, cur.id, made.history.map(h => (agentId === undefined ? h : { at: h.at, text: `[에이전트 ${label}] ${h.text}` })), cur.eol)
    const text = serialise(doc, cur.eol)
    // Do not create the file before the first item exists; rewrite an old file to drop its history section.
    if (cur.exists ? text !== serialise(live(cur.doc), cur.eol) || cur.doc.history.length > 0 : !isEmpty(doc)) {
      await $.fs.write(cur.path, text)
    }
    if (agentId !== undefined) {
      await update($, agents, a => ({ ...a, [agentId]: { label, doc } }))
      return out
    }
    await update($, view, () => doc)
    await maybeAutoOpen($, doc)
    return out
  })
  lock = run.catch(() => undefined)
  return run
}

// A press in the pane: edits the file through mutate and records what changed for the model.
async function press($: Ctx, fn: (doc: Doc) => { doc: Doc; change?: Change }): Promise<void> {
  try {
    const change = await mutate($, d => {
      const r = fn(d)
      return { doc: r.doc, out: r.change }
    })
    if (change !== undefined) await update($, changes, l => pushChange(l, change))
  } catch (err) {
    $.ui.log(`open-items: press failed: ${String(err)}`, { to: 'debug' })
  }
}

// The person's check: first keep the row on screen (its branch stays open, a step that would
// fold stays shown), then write.
async function checkRow($: Ctx, path: string[], isDone: boolean): Promise<void> {
  try {
    const after = setDoneAt(await read($, view), path, isDone).doc
    await update($, tree, t => ({ open: { ...keepVisible(after, t.open, path) } }))
  } catch (err) {
    $.ui.log(`open-items: keep-visible failed: ${String(err)}`, { to: 'debug' })
  }
  await press($, d => setDoneAt(d, path, isDone))
}

async function endAgents($: Ctx, sessionId: string): Promise<void> {
  const dir = `${await rootOf($)}/${DIR}/${AGENT_DIR}`
  if (!(await $.fs.exists(dir))) return
  const names = (await $.fs.list(dir)).filter(f => f.kind === 'file' && isSessionAgentFile(f.name, sessionId)).map(f => f.name)
  const labels = await read($, agents)
  const found: { path: string; line: string | null }[] = []
  for (const name of names) {
    const path = `${dir}/${name}`
    const raw = String(await $.fs.read(path))
    if (raw === '') continue
    const fileAgent = agentIdOfFile(name, sessionId)
    const label = Object.entries(labels).find(([id]) => id.replace(/[^A-Za-z0-9_-]/g, '_') === fileAgent)?.[1]?.label ?? fileAgent.slice(0, 6)
    found.push({ path, line: agentSummary(label, parse(raw)) })
  }
  // The record first: a cut-off after this loses only the clean-up, never the lines.
  const lines = found.flatMap(f => (f.line === null ? [] : [f.line]))
  if (lines.length > 0) {
    const at = now()
    await mutate($, d => ({ doc: pushHistory(d, lines, at), out: null }))
  }
  for (const f of found) await $.fs.write(f.path, '')
  await update($, agents, () => ({}))
}

async function refresh($: Ctx): Promise<Doc> {
  const { doc } = await load($)
  await update($, view, () => live(doc))
  await syncPane($)
  await maybeAutoOpen($, doc)
  return doc
}

// Whether the engine shows the pane now; the band hides itself while it does.
async function syncPane($: Ctx): Promise<boolean> {
  let isPlaced = false
  try {
    isPlaced = (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)
  } catch {
    return false
  }
  const cur = await read($, pane)
  if (cur.isPlaced !== isPlaced) await update($, pane, f => ({ ...f, isPlaced }))
  return isPlaced
}

async function openPane($: Ctx): Promise<string> {
  try {
    // No surface (a -p run, background): nothing can draw it, and asking logs an error.
    if ((await $.session.surfaces()).length === 0) return '화면이 없어 패널을 열지 않았습니다.'
    const r = await $.ui.open({ id: PANE, title: PANE_TITLE })
    await syncPane($)
    return r.isPlaced ? '패널을 열었습니다.' : `패널이 열렸지만 아직 그려지지 않습니다(${r.reason}).`
  } catch (err) {
    return `패널을 열지 못했습니다: ${String(err)}`
  }
}

// Opens the pane once per session when the list first becomes non-empty,
// and never again after the person closed it.
async function maybeAutoOpen($: Ctx, doc: Doc): Promise<void> {
  if (isEmpty(doc)) return
  const f = await read($, pane)
  if (f.hasAutoOpened || f.isDismissed) return
  await update($, pane, g => ({ ...g, hasAutoOpened: true }))
  await openPane($)
}

const TEXT_FIELDS = ['focus', 'plan', 'add', 'done', 'ask', 'answered', 'defer', 'remove', 'undefer', 'drop', 'adopt'] as const // drop: old name, kept only to answer with a hint

// Models sometimes send a number or a list where a string is asked for.
function coerce(raw: Record<string, unknown>): Input {
  const out: Input = {}
  for (const k of TEXT_FIELDS) {
    const v = raw[k]
    if (typeof v === 'string') out[k] = v
    else if (typeof v === 'number') out[k] = String(v)
    else if (Array.isArray(v)) out[k] = v.map(String).join(k === 'plan' || k === 'add' || k === 'ask' || k === 'defer' ? '\n' : ' ')
  }
  out.show = raw.show === true || raw.show === 'true'
  return out
}

// Copies another list into this (empty) session list, then empties the source:
// $.fs has no rename, so the source is rewritten as bare headings.
async function adopt($: Ctx, key: string): Promise<string | null> {
  const run = lock.then(async (): Promise<string | null> => {
    const cur = await load($)
    if (!isBlank(cur.doc)) return '실패: 이 세션 목록이 비어 있지 않아 adopt할 수 없습니다.'
    const others = await otherLists($, cur)
    const stem = resolveAdopt(others.map(o => o.stem), key)
    if (stem === undefined) return `실패: 이어받을 목록 "${key}"을(를) 찾지 못했습니다.`
    const src = sourcePath(cur, stem)
    const raw = String(await $.fs.read(src))
    const doc = parse(raw)
    // Its history comes along: a legacy section in the list, and its history file (emptied like the list).
    const srcHist = stem === LEGACY_STEM ? undefined : `${cur.root}/${DIR}/${HISTORY_DIR}/${stem}.md`
    const fromFile = srcHist !== undefined && (await $.fs.exists(srcHist)) ? String(await $.fs.read(srcHist)) : ''
    await appendHistory($, cur.root, cur.id, [...doc.history, ...parseHistory(fromFile)], cur.eol)
    await $.fs.write(cur.path, serialise(live(doc), cur.eol))
    if (srcHist !== undefined && fromFile !== '') await $.fs.write(srcHist, '')
    await $.fs.write(src, serialise(emptyDoc(), detectEol(raw)))
    await update($, view, () => live(doc))
    await maybeAutoOpen($, doc)
    return null
  })
  lock = run.then(() => undefined, () => undefined)
  return run
}

// The list text, then one line with the record's count and its file (project-relative).
async function withHistory($: Ctx, text: string, agentId?: string): Promise<string> {
  if (agentId !== undefined) return text
  const h = await readHistory($)
  const line = historyLine(h.entries.length, h.rel)
  return line === null ? text : `${text}\n${line}`
}

async function readHistory($: Ctx): Promise<{ entries: HistoryEntry[]; rel: string }> {
  const root = await rootOf($)
  const path = await historyPath($, root, await $.session.id())
  const entries = (await $.fs.exists(path)) ? parseHistory(String(await $.fs.read(path))) : []
  return { entries, rel: path.slice(root.length + 1) }
}

async function handle($: Ctx, raw: Input, agentId?: string): Promise<string> {
  let note = ''
  const input: Input = { ...raw }
  if (agentId !== undefined && typeof input.adopt === 'string') return '실패: 하위 에이전트는 adopt할 수 없습니다.'
  if (typeof input.adopt === 'string') {
    const err = await adopt($, input.adopt)
    if (err !== null) return err
    note = `이어받음: ${input.adopt}(원본은 빈 목록으로 비움). `
  }
  delete input.adopt
  if (note !== '' && !isWrite(input)) {
    const doc = (await load($, agentId)).doc
    return note + (input.show ? await withHistory($, formatList(doc)) : summary(doc))
  }
  if (!isWrite(input)) {
    const doc = (await load($, agentId)).doc
    return input.show ? await withHistory($, formatList(doc), agentId) : summary(doc)
  }
  const at = now()
  const out = await mutate(
    $,
    d => {
      const r = applyInput(d, input, at)
      return { doc: r.doc, out: r }
    },
    agentId,
  )
  return note + (input.show ? await withHistory($, formatList(out.doc), agentId) : summary(out.doc, out.errors))
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.tool.register({
      name: 'open_items',
      description: DESCRIPTION,
      inputSchema: SCHEMA,
      isDeferred: false,
    })
    await $.command.register({
      name: 'open-items',
      description: '미결 항목(하던 일 / 결정 대기 / 미룬 일) 전체 목록 보기',
      argumentHint: '[history]',
    })
    try {
      await refresh($)
    } catch (err) {
      $.ui.log(`open-items: could not read the list: ${String(err)}`, { to: 'debug' })
    }
    return next(e)
  })

  on('command.run', { command: 'open-items' }, async ($, e) => {
    try {
      if (e.args.trim() === 'history') {
        const h = await readHistory($)
        const last = h.entries.slice(-20).map(x => `${x.at} ${x.text}`)
        return { text: last.length === 0 ? '지난 기록이 없습니다.' : `${last.join('\n')}\n${historyLine(h.entries.length, h.rel)}` }
      }
      const doc = await refresh($)
      const hint = hintLine(await otherLists($, await load($)))
      const text = (await withHistory($, formatList(doc))) + (hint === null ? '' : `
${hint}`)
      // A second /open-items closes the pane; the person's own close sticks.
      if (await syncPane($)) {
        await update($, pane, f => ({ ...f, isDismissed: true }))
        await $.ui.close({ id: PANE })
        await syncPane($)
        return { text: `${text}

패널을 닫았습니다.` }
      }
      return { text: `${text}

${await openPane($)}` }
    } catch (err) {
      return { text: `목록을 읽지 못했습니다: ${String(err)}` }
    }
  })

  // The model's tool.
  on('tool.call', { tool: TOOL }, async ($, e) => {
    try {
      const input = coerce(e as Record<string, unknown>)
      const result = await handle($, input, e.agentId)
      // A decision put on the list this turn (main thread; a subagent's list is its own).
      if (e.agentId === undefined && (input.ask ?? '').trim() !== '') await markRecorded($)
      if (e.agentId === undefined && ([input.plan, input.add, input.ask, input.defer] as (string | undefined)[]).some(v => (v ?? '').trim() !== '')) await clearReports($)
      return { result }
    } catch (err) {
      return { result: `실패: ${String(err)}` }
    }
  })

  // Automatic capture of AskUserQuestion: pending before, removed once answered.
  on('tool.call', { tool: 'AskUserQuestion' }, async ($, e, next) => {
    if (e.agentId !== undefined) return next(e)
    await markRecorded($).catch(() => undefined)
    const questions = (e.questions ?? []).map(q => q.question).filter(Boolean)
    try {
      await mutate($, d => {
        let doc = d
        for (const q of questions) doc = addDecision(doc, q).doc
        return { doc, out: null }
      })
    } catch (err) {
      $.ui.log(`open-items: capture failed: ${String(err)}`, { to: 'debug' })
    }

    const ran = await next(e)

    try {
      // Only a result that carries a non-empty answer for the question clears it.
      // A dismissed dialog (deny / error / no answers) leaves it pending.
      if (ran.deny === undefined && ran.isError !== true) {
        const answers = (ran.result as { answers?: Record<string, unknown> } | undefined)?.answers
        const given: Record<string, string> = {}
        const answered = questions.filter(q => {
          const a = answers?.[q]
          if (typeof a === 'string' && a.trim() !== '') given[q] = a
          return q in given
        })
        const at = now()
        if (answered.length > 0) await mutate($, d => ({ doc: removeExact(d, answered, at, given), out: null }))
      }
    } catch (err) {
      $.ui.log(`open-items: clearing answers failed: ${String(err)}`, { to: 'debug' })
    }
    return ran
  })

  // Reminder as hidden context after the prompt (a new row at the end of the
  // thread), not a system-prompt section: a section is fixed for a thread.
  on('prompt.submit', async ($, e, next) => {
    if (e.command !== undefined || e.isMeta) return next(e)
    const notes: string[] = []
    // A prompt that begins a turn (not one delivered into a running turn) closes the last turn's check:
    // one line if the block's turn still recorded nothing, then the flag starts over. A turn continued
    // by a Stop block raises no prompt.submit, so it keeps the flag.
    if (e.turnId === undefined) {
      try {
        const st = await read($, check)
        const late = lateLine(st)
        if (late !== null) notes.push(late)
        const lateReports = reportLateLine(reportsOf(st))
        if (lateReports !== null) notes.push(lateReports)
        // Notes not yet told stay for the next Stop; told ones were said once and go.
        await update($, check, () => ({ ...CHECK_EMPTY, reports: reportsOf(st).filter(n => !n.isTold) }))
      } catch (err) {
        $.ui.log(`open-items: check reset failed: ${String(err)}`, { to: 'debug' })
      }
    }
    try {
      const note = reminder(await refresh($))
      if (note !== null) notes.push(note)
      // What the person changed in the pane since the last prompt: said once.
      const mine = changesLine(await read($, changes))
      if (mine !== null) {
        notes.push(mine)
        await update($, changes, () => [])
      }
      // Other sessions' lists: offered on this session's first prompt only.
      const cur = await load($)
      if (!hinted.has(cur.id)) {
        hinted.add(cur.id)
        const hint = hintLine(await otherLists($, cur))
        if (hint !== null) notes.push(hint)
      }
    } catch (err) {
      $.ui.log(`open-items: reminder skipped: ${String(err)}`, { to: 'debug' })
    }
    return next(notes.length === 0 ? e : { ...e, context: [...(e.context ?? []), ...notes] })
  })

  // Plan gate: no edit or agent call while the plan has no open step.
  on('tool.call', { tool: 'Edit' }, async ($, e, next) => {
    const deny = await gateDeny($, e.agentId, e.file_path)
    return deny === null ? next(e) : { deny }
  })
  on('tool.call', { tool: 'Write' }, async ($, e, next) => {
    const deny = await gateDeny($, e.agentId, e.file_path)
    return deny === null ? next(e) : { deny }
  })
  on('tool.call', { tool: 'NotebookEdit' }, async ($, e, next) => {
    const deny = await gateDeny($, e.agentId, e.notebook_path)
    return deny === null ? next(e) : { deny }
  })
  on('tool.call', { tool: 'Agent' }, async ($, e, next) => {
    const deny = await gateDeny($, e.agentId, undefined)
    return deny === null ? next(e) : { deny }
  })

  // Mirror of the built-in task list into the plan: add, mark done, remove only what we added.
  // Main thread only, after the call succeeded; the model's own steps are never touched.
  on('tool.call', { tool: 'TaskCreate' }, async ($, e, next) => {
    const ran = await next(e)
    if (e.agentId !== undefined || ran.deny !== undefined || ran.isError === true) return ran
    try {
      const id = (ran.result as { task?: { id?: string } } | undefined)?.task?.id
      const r = await mutate($, d => {
        const a = mirrorAdd(d, e.subject)
        return { doc: a.doc, out: a.isOwn }
      })
      if (id !== undefined) await update($, mirror, m => ({ tasks: { ...m.tasks, [id]: { text: oneLine(e.subject), isOwn: r } } }))
    } catch (err) {
      $.ui.log(`open-items: task mirror failed: ${String(err)}`, { to: 'debug' })
    }
    return ran
  })

  on('tool.call', { tool: 'TaskUpdate' }, async ($, e, next) => {
    const ran = await next(e)
    if (e.agentId !== undefined || ran.deny !== undefined || ran.isError === true) return ran
    if ((ran.result as { success?: boolean } | undefined)?.success !== true) return ran
    try {
      const task = (await read($, mirror)).tasks[e.taskId]
      if (task === undefined) return ran
      if (e.status === 'completed') await mutate($, d => ({ doc: mirrorDone(d, task.text), out: null }))
      if (e.status === 'deleted') {
        if (task.isOwn) await mutate($, d => ({ doc: mirrorRemove(d, task.text), out: null }))
        await update($, mirror, m => {
          const { [e.taskId]: _gone, ...rest } = m.tasks
          return { tasks: rest }
        })
      }
    } catch (err) {
      $.ui.log(`open-items: task mirror failed: ${String(err)}`, { to: 'debug' })
    }
    return ran
  })

  on('tool.call', { tool: 'TodoWrite' }, async ($, e, next) => {
    const ran = await next(e)
    if (e.agentId !== undefined || ran.deny !== undefined || ran.isError === true) return ran
    try {
      await mutate($, d => ({ doc: mirrorTodos(d, e.todos), out: null }))
    } catch (err) {
      $.ui.log(`open-items: todo mirror failed: ${String(err)}`, { to: 'debug' })
    }
    return ran
  })

  // A subagent's label for the pane: its description (else its type), known once it started.
  on('agent.spawn', async ($, e, next) => {
    const ran = await next(e)
    const id = ran.agentId
    if (ran.deny === undefined && id !== undefined) {
      const label = oneLine(e.description || e.subagentType || '').slice(0, 40)
      await update($, agents, a => ({ ...a, [id]: { label: label === '' ? id.slice(0, 6) : label, doc: a[id]?.doc ?? EMPTY } })).catch(() => undefined)
    }
    return ran
  })

  // The session is over (not a resume): fold what the agents finished into the main record, then
  // clear their files. $.fs cannot delete, so each is emptied (a 0-byte file nothing lists).
  on('session.end', async ($, e, next) => {
    if (isFinalEnd(e.reason)) {
      try {
        await endAgents($, e.sessionId)
      } catch (err) {
        $.ui.log(`open-items: agent cleanup failed: ${String(err)}`, { to: 'debug' })
      }
    }
    return next(e)
  })

  // A subagent's report that lists unverified items: remember it until the PM puts something on the board.
  // The report passes through as it came; any failure here is only logged.
  on('agent.report', async ($, e, next) => {
    const ran = await next(e)
    try {
      if (e.parentAgentId !== undefined || ran.consumed !== undefined) return ran
      const label = (await read($, agents))[e.agentId]?.label ?? e.agentId.slice(0, 6)
      const note = reportNote(label, e.text)
      if (note !== null) await update($, check, c => ({ ...c, reports: addReport(reportsOf(c), note) }))
    } catch (err) {
      $.ui.log(`open-items: report check skipped: ${String(err)}`, { to: 'debug' })
    }
    return ran
  })

  // Turn-end check (main thread, once per turn): unverified items of a subagent report not put on the board
  // (mechanical, no model call), and a reply that asked for a decision with nothing recorded (judged; the
  // decisions already pending are shown to the judge). Both go into one block.
  // The hooks beneath run first, so their decisions stay and a block of theirs is left as it is.
  // Any failure lets the turn end.
  on('classic.Stop', async ($, e, next) => {
    const ran = await next(e)
    try {
      if (ran.block !== undefined || e.agent_id !== undefined || e.stop_hook_active === true) return ran
      const st = await read($, check)
      let question: string | null = null
      if (shouldJudge(e, st)) {
        let pending: string[] = []
        try {
          pending = (await load($)).doc.decisions
        } catch (err) {
          $.ui.log(`open-items: pending decisions unread: ${String(err)}`, { to: 'debug' })
        }
        const r = await $.model.complete({
          model: JUDGE_MODEL,
          system: judgeSystem(pending),
          prompt: judgePrompt(e.last_assistant_message ?? '', pending),
          maxTokens: JUDGE_MAX_TOKENS,
          timeoutMs: JUDGE_TIMEOUT_MS,
        })
        $.ui.log(`open-items: judge ${r.isAnswered ? r.text : r.reason}`, { to: 'debug' })
        const verdict = r.isAnswered ? parseVerdict(r.text) : null
        if (verdict !== null && verdict.needs) question = verdict.question
      }
      // Read after the judge: a report that arrived while it ran counts.
      const noteText = reportMessage(reportsOf(await read($, check)))
      if (noteText === '' && question === null) return ran
      await update($, check, c => ({ ...c, asked: question ?? c.asked, reports: reportsOf(c).map(n => ({ ...n, isTold: true })) }))
      return { ...ran, block: [noteText, question === null ? '' : blockMessage(question)].filter(t => t !== '').join('\n') }
    } catch (err) {
      $.ui.log(`open-items: stop check skipped: ${String(err)}`, { to: 'debug' })
      return ran
    }
  })

  // Pick up hand edits to the file between prompts.
  on('turn.complete', async ($, e, next) => {
    if (e.agentId === undefined) await refresh($).catch(() => undefined)
    return next(e)
  })

  // The person closing the pane (mark or key) means: do not auto-open it again.
  on('ui.close', async ($, e, next) => {
    const ran = await next(e)
    if (e.id === PANE) {
      if (e.origin.kind === 'person') await update($, pane, f => ({ ...f, isDismissed: true }))
      await syncPane($).catch(() => false)
    }
    return ran
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const doc = await read($, view)
    const open = (await read($, tree)).open
    const { Box, Text, Button } = $.ui.resolve(e)
    const ag = Object.entries(await read($, agents)).filter(([, a]) => a?.doc && !isBlank(a.doc))

    if (isBlank(doc) && ag.length === 0) return <Text dimColor>열린 항목이 없습니다.</Text>

    const p = progress(doc)
    const lines = paneLines(doc, 3, open)
    const setOpen = (key: string, isOpen: boolean) => update($, tree, t => ({ open: { ...t.open, [key]: isOpen } }))
    const n = doc.decisions.length
    return (
      <Box flexDirection="column">
        {doc.focus !== '' && (
          <Box flexDirection="column">
            <Text bold>하던 일</Text>
            <Text>{doc.focus}</Text>
          </Box>
        )}
        {doc.plan.length > 0 && (
          <Box flexDirection="column" marginTop={doc.focus !== '' ? 1 : 0}>
            <Text bold>{`계획  ${p.done}/${p.total}  ${bar(p.done, p.total)}`}</Text>
            {lines.map(l => {
              const k = l.kind === 'collapsed' ? FOLD_KEY : pathKey(l.path)
              // '+' / '-' open and close; the mark (✔ ☐ ▸) checks. '▸' stays the current step only.
              const label =
                l.kind === 'next' ? (
                  <Text bold color="success">{` ${l.label}`}</Text>
                ) : l.kind === 'todo' ? (
                  <Text>{` ${l.label}`}</Text>
                ) : (
                  <Text dimColor>{` ${l.label}`}</Text>
                )
              return (
                <Box>
                  <Text>{'  '.repeat(l.depth)}</Text>
                  {l.kind === 'collapsed' ? (
                    <Button plain key="open:fold" onPress={() => setOpen(k, !l.isOpen)}>
                      {`${l.isOpen ? '-' : '+'} ${l.text}`}
                    </Button>
                  ) : l.isParent ? (
                    <Button plain key={`open:${k}`} onPress={() => setOpen(k, !l.isOpen)}>
                      {l.isOpen ? '-' : '+'}
                    </Button>
                  ) : (
                    <Text> </Text>
                  )}
                  {l.kind !== 'collapsed' && <Text> </Text>}
                  {l.kind !== 'collapsed' && (
                    <Button plain key={`check:${k}`} onPress={() => checkRow($, l.path, !l.isDone)}>
                      {l.mark}
                    </Button>
                  )}
                  {l.kind !== 'collapsed' && label}
                </Box>
              )
            })}
          </Box>
        )}
        <Box flexDirection="column" marginTop={doc.focus !== '' || doc.plan.length > 0 ? 1 : 0}>
          {n > 0 ? (
            <Text bold color="warning">{`사용자 결정 대기 ${n}건`}</Text>
          ) : (
            <Text bold>사용자 결정 대기</Text>
          )}
          {n === 0 && <Text dimColor>없음</Text>}
          {doc.decisions.map((t, i) => (
            <Box>
              <Button plain key={`decision:${t}`} onPress={() => press($, d => resolveRow(d, 'decisions', t, now()))}>
                ☐
              </Button>
              <Text>{` ${i + 1}. ${t}`}</Text>
            </Box>
          ))}
        </Box>
        {doc.deferred.length > 0 && (
          <Box flexDirection="column" marginTop={1}>
            <Text bold>{`미룬 일 ${doc.deferred.length}건`}</Text>
            {doc.deferred.map((t, i) => (
              <Box>
                <Button plain key={`deferred:${t}`} onPress={() => press($, d => resolveRow(d, 'deferred', t, now()))}>
                  ☐
                </Button>
                <Text>{` ${i + 1}. ${t}`}</Text>
              </Box>
            ))}
          </Box>
        )}
        {ag.length > 0 && (
          <Box flexDirection="column" marginTop={1}>
            <Text bold>{`하위 에이전트 ${ag.length}명`}</Text>
            {ag.map(([id, a]) => {
              const k = agentOpenKey(id)
              const isOpen = open[k] === true
              const p2 = progress(a.doc as Doc)
              const cur = currentText(a.doc as Doc)
              return (
                <Box flexDirection="column">
                  <Button plain key={`agent:${id}`} onPress={() => setOpen(k, !isOpen)}>
                    {`${isOpen ? '-' : '+'} ${a.label}  ${p2.done}/${p2.total}${cur === undefined ? '' : ` ▸ ${cur}`}`}
                  </Button>
                  {isOpen && paneLines(a.doc as Doc, 3, {}).map(l => <Text dimColor>{`${'  '.repeat(l.depth + 1)}${l.text}`}</Text>)}
                </Box>
              )
            })}
          </Box>
        )}
      </Box>
    )
  })

  // One row per plugin: token-weather's own AbovePrompt row is drawn beside this one.
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const doc = await read($, view)
    const flags = await read($, pane)
    // The same facts are in the pane while it is drawn: show the band only otherwise.
    if (e.props.hasSurvey || isEmpty(doc) || flags.isPlaced) return next(e)

    const { Box, Text } = $.ui.resolve(e)
    const b = bandParts(doc, e.props.bodyColumns)
    const lead = b.focus !== '' || b.plan !== ''
    const mid = lead && b.decisions !== ''

    return (
      <Box>
        {b.focus !== '' && <Text>{b.focus}</Text>}
        {b.focus !== '' && b.plan !== '' && <Text>{'  '}</Text>}
        {b.plan !== '' && <Text dimColor>{b.plan}</Text>}
        {mid && <Text dimColor> │ </Text>}
        {b.decisions !== '' && (
          <Text bold color="warning">
            {b.decisions}
          </Text>
        )}
        {b.deferred !== '' && (lead || b.decisions !== '') && <Text dimColor> │ </Text>}
        {b.deferred !== '' && <Text dimColor>{b.deferred}</Text>}
      </Box>
    )
  })
}
