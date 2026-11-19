import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { GateFile, GateItem, GateState } from '../types/index'
import {
  MSG,
  applyEdit,
  atText,
  canonRel,
  buildView,
  deltaOf,
  hashText,
  isLong,
  isProtectedRel,
  longSummary,
  mapSpan,
  outcomeLine,
  askOptions,
  askText,
  parseAnswer,
  protectedRel,
  relPath,
  spansOverlap,
  splitLines,
  tabLabel,
  toLines,
  validateEdit,
  wasLine,
  wasMatches,
} from './gate'
import type { RawEdit, Span } from './gate'

const PANE = 'doc-gate'
const PANE_TITLE = '지시 문서 수정 제안'
const TOOL = 'mcp__doc-gate__doc_gate'
const SCRATCH = '.scratch/doc-gate'

const EMPTY: GateState = { items: [], files: {}, active: 0, seq: 0, placed: false }
// Change the tag when a field changes: a value stored under another tag reads as absent.
const gate = atom({ plugin: 'doc-gate', key: 'gate' } as const, EMPTY, { shape: 'gate-2' })

const DESCRIPTION =
  '지시 문서(CLAUDE·HANDOFF·ORCHESTRATION·CODING_GUIDE, .claude/agents·skills, settings.json) 수정 제안. 직접 편집 불가, 사람이 승인해야 반영. ' +
  'at="49"|"49-51"|"49+"(뒤에 삽입, 0+=맨위), was=그 줄 앞 8자 이상, to=새 텍스트(""=삭제), why=한 줄. 여러 건 한 번에. 사람이 바로 승인/거절하고 결과가 한 줄로 옴.'

const SCHEMA = {
  type: 'object',
  properties: {
    edits: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          f: { type: 'string' },
          at: { type: 'string' },
          was: { type: 'string' },
          to: { type: 'string' },
          why: { type: 'string' },
        },
        required: ['f', 'at', 'was', 'to'],
      },
    },
  },
  required: ['edits'],
}

type Ctx = EngineInterface

const rootOf = async ($: Ctx): Promise<string> => (await $.session.root()).replace(/[\\/]+$/, '')

// One state change at a time: the tool, the buttons and the pane's close never interleave.
let lock: Promise<unknown> = Promise.resolve()
function serial<T>(fn: () => Promise<T>): Promise<T> {
  const run = lock.then(fn)
  lock = run.then(() => undefined, () => undefined)
  return run
}

const clone = (st: GateState): GateState => JSON.parse(JSON.stringify(st)) as GateState

// Models sometimes send the list as a JSON string, or numbers for strings.
function coerceEdits(raw: unknown): RawEdit[] {
  let list: unknown = raw
  if (typeof list === 'string') {
    try {
      list = JSON.parse(list)
    } catch {
      return []
    }
  }
  if (!Array.isArray(list)) return []
  const s = (v: unknown): string => (typeof v === 'string' ? v : v === undefined || v === null ? '' : String(v))
  return list.map(x => {
    const o = (x ?? {}) as Record<string, unknown>
    return { f: s(o.f), at: s(o.at), was: s(o.was), to: s(o.to), why: s(o.why) }
  })
}

const baseName = (rel: string): string => rel.slice(rel.lastIndexOf('/') + 1)

// Removes a scratch file: $.fs has no delete, so a host command does it, and an
// empty file is the fallback.
async function removeScratch($: Ctx, root: string, rel: string): Promise<void> {
  const abs = `${root}/${rel}`
  try {
    const isWin = /^[A-Za-z]:/.test(root)
    const argv = isWin ? ['cmd', '/c', 'del', '/f', '/q', abs.replace(/\//g, '\\')] : ['rm', '-f', abs]
    const r = await $.process.run(argv)
    if (r.exitCode !== 0) throw new Error('rm failed')
  } catch {
    try {
      await $.fs.write(abs, '')
    } catch {
      // nothing more to do
    }
  }
}

async function cleanup($: Ctx, root: string, item: GateItem): Promise<void> {
  if (item.proposedPath === undefined) return
  await removeScratch($, root, item.proposedPath)
  delete item.proposedPath
}

const spanOf = (item: GateItem): Span => ({ s: item.s, e: item.e, insert: item.e < item.s })

// Opens the pane and records whether a surface placed it. Unasked, it waits below 144 columns.
async function openPane($: Ctx): Promise<boolean> {
  let placed = false
  try {
    placed = (await $.ui.open({ id: PANE, title: PANE_TITLE, focus: true })).isPlaced
  } catch {
    placed = false
  }
  await update($, gate, g => ({ ...g, placed }))
  return placed
}

// Reads whether the engine shows the pane now and keeps the flag the band reads.
async function syncPlaced($: Ctx): Promise<boolean> {
  let placed = false
  try {
    placed = (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)
  } catch {
    return (await read($, gate)).placed
  }
  if ((await read($, gate)).placed !== placed) await update($, gate, g => ({ ...g, placed }))
  return placed
}

// ------------------------------------------------------------ dialogs

const nowMs = async ($: Ctx): Promise<number> => {
  try {
    return await $.clock.now()
  } catch {
    return 0
  }
}

// Shows each new proposal in the engine's own question dialog (any terminal width, no
// pane) and waits: a `$` call in flight stops the hook's budget clock. The answer is
// the person's; a dismissed dialog rejects the rest. A dialog that fails at once (nothing
// can show it) falls back to the pane, the notice and /doc-gate, with nothing decided.
async function dialogs($: Ctx, root: string, ids: number[], errors: string[]): Promise<{ result: string }> {
  const total = ids.length
  let stopped = ''
  let usable = true
  for (let k = 0; k < ids.length; k++) {
    const id = ids[k] as number
    const st = await read($, gate)
    const item = st.items.find(i => i.n === id)
    if (item === undefined || item.status !== 'pending') continue
    const waiting = ids.slice(k).filter(x => st.items.some(i => i.n === x && i.status === 'pending')).length
    const t0 = await nowMs($)
    let answer: string
    try {
      answer = await $.ui.ask(askText(item, k + 1, total), { options: askOptions(waiting), header: '수정 제안' })
    } catch {
      if ((await nowMs($)) - t0 < 1000) {
        usable = false
        break
      }
      // Dismissed by the person: this one and the rest are rejected.
      stopped = '질문 닫음 — 나머지 거절'
      await decide($, ids.slice(k), false)
      break
    }
    const a = parseAnswer(answer)
    if (a === 'yesAll' || a === 'noAll') {
      await decide($, ids.slice(k), a === 'yesAll')
      break
    }
    await decide($, [id], a === 'yes')
  }

  if (!usable) {
    // Nothing could show the dialog: keep what is undecided for the pane.
    const placed = await openPane($)
    const first = ids[0] as number
    const last = ids[ids.length - 1] as number
    const range = first === last ? `${first}번` : `${first}~${last}번`
    const errText = errors.length > 0 ? ` · 오류 ${errors.length}(${errors.join(', ')})` : ''
    const tail = placed ? '사용자 결정 대기' : '패널이 열리지 않았습니다. 사용자가 /doc-gate 를 입력하면 열립니다'
    return { result: `접수 ${total}건(${range}) — ${tail}${errText}` }
  }

  // Report the final outcome here, so the next prompt carries no follow-up line for these.
  const st = await read($, gate)
  const done = st.items.filter(i => ids.includes(i.n) && i.status !== 'pending')
  await update($, gate, g => ({ ...g, items: g.items.map(i => (ids.includes(i.n) && i.status !== 'pending' ? { ...i, reported: true } : i)) }))
  const extra = [stopped, errors.length > 0 ? `입력 오류 ${errors.length}(${errors.join(', ')})` : ''].filter(Boolean)
  return { result: [outcomeLine(done, 0, ''), ...extra].join(' · ') }
}

// ------------------------------------------------------------ proposing

async function propose($: Ctx, input: { edits?: unknown; agentId?: string }): Promise<{ result: string } | { deny: string }> {
  if (input.agentId !== undefined) return { deny: MSG.subagent }
  const edits = coerceEdits(input.edits)
  if (edits.length === 0) return { result: '제안 없음 — edits가 비어 있습니다' }
  // Nothing can ask the person (headless, background): apply nothing, say so once.
  let surfaces: readonly string[] = []
  try {
    surfaces = await $.session.surfaces()
  } catch {
    surfaces = []
  }
  if (surfaces.length === 0) return { result: MSG.noSurface }

  const root = await rootOf($)
  const step = await serial(async (): Promise<{ result: string } | { fresh: number[]; errors: string[] }> => {
    const st = clone(await read($, gate))
    // Decided and reported items are history: drop them.
    st.items = st.items.filter(i => !(i.status !== 'pending' && i.reported))
    const hadPending = st.items.some(i => i.status === 'pending')
    const fresh: GateItem[] = []
    const errors: string[] = []
    const cache = new Map<string, string | undefined>()

    for (let idx = 0; idx < edits.length; idx++) {
      const ed = edits[idx] as RawEdit
      const fail = (why: string): void => {
        errors.push(`${idx + 1}번째 ${why}`)
      }
      const rel0 = relPath(root, ed.f)
      const rel = rel0 === null ? null : canonRel(rel0)
      if (rel === null || !isProtectedRel(rel)) {
        fail(MSG.notTarget)
        continue
      }
      const key = rel.toLowerCase()
      if (!cache.has(key)) {
        try {
          cache.set(key, String(await $.fs.read(`${root}/${rel}`)))
        } catch {
          cache.set(key, undefined)
        }
      }
      const text = cache.get(key)
      if (text === undefined) {
        fail('파일 없음')
        continue
      }
      const h = hashText(text)
      let f: GateFile | undefined = st.files[key]
      if (f === undefined || f.hash !== h) {
        f = { epoch: (f?.epoch ?? 0) + 1, ver: 0, hash: h, log: [] }
        st.files[key] = f
      }
      const lines = splitLines(text)
      const v = validateEdit(lines, ed)
      if ('err' in v) {
        fail(v.err)
        continue
      }
      const clash = [...st.items, ...fresh].some(
        o => o.file.toLowerCase() === key && o.status === 'pending' && o.epoch === f.epoch && o.baseVer === f.ver && spansOverlap(spanOf(o), v.span),
      )
      if (clash) {
        fail(MSG.overlap)
        continue
      }
      const newCount = toLines(ed.to).length
      const long = isLong(v.span, newCount)
      st.seq += 1
      const item: GateItem = {
        n: st.seq,
        file: rel,
        at: atText(v.span),
        s: v.span.s,
        e: v.span.e,
        to: ed.to,
        was: ed.was,
        why: ed.why,
        epoch: f.epoch,
        baseVer: f.ver,
        long,
        view: buildView(lines, v.span, ed.to, long),
        status: 'pending',
        reported: false,
      }
      if (long) {
        // The whole proposed file, for an editor's side-by-side view.
        const rp = `${SCRATCH}/${item.n}-${baseName(rel)}`
        try {
          await $.fs.write(`${root}/${rp}`, applyEdit(text, v.span, ed.to))
          item.proposedPath = rp
        } catch {
          st.seq -= 1
          fail('제안 파일을 쓰지 못함')
          continue
        }
      }
      fresh.push(item)
    }

    if (fresh.length === 0) return { result: `접수 0 · 오류 ${errors.length}(${errors.join(', ')})` }

    st.items.push(...fresh)
    if (!hadPending) st.active = (fresh[0] as GateItem).n
    await update($, gate, () => st)

    return { fresh: fresh.map(i => i.n), errors }
  })
  if ('result' in step) return step
  return dialogs($, root, step.fresh, step.errors)
}

// ------------------------------------------------------------ deciding

// Applies one approved edit to the file on disk; sets the item's outcome.
async function applyOne($: Ctx, st: GateState, item: GateItem, root: string): Promise<void> {
  const bad = (why: string): void => {
    item.status = 'error'
    item.note = why
  }
  const key = item.file.toLowerCase()
  const f = st.files[key]
  if (f === undefined || f.epoch !== item.epoch) return bad(MSG.stale)
  const abs = `${root}/${item.file}`
  let text: string
  try {
    text = String(await $.fs.read(abs))
  } catch {
    return bad('읽기 실패')
  }
  if (hashText(text) !== f.hash) return bad(MSG.stale)
  const span = mapSpan(spanOf(item), item.baseVer, f.log)
  if (span === null) return bad(MSG.overlap)
  const lines = splitLines(text)
  if (span.e > lines.length || span.s < 1) return bad(MSG.stale)
  const wl = wasLine(span)
  if (wl > 0 && !wasMatches((lines[wl - 1] as { body: string }).body, item.was)) return bad(MSG.stale)
  const next = applyEdit(text, span, item.to)
  try {
    await $.fs.write(abs, next)
  } catch {
    return bad('쓰기 실패')
  }
  f.ver += 1
  f.hash = hashText(next)
  f.log.push({ ver: f.ver, s: span.s, e: span.e, delta: deltaOf(span, item.to) })
  item.status = 'applied'
}

function nextActive(st: GateState, from: number): number {
  const order = st.items
  const at = Math.max(0, order.findIndex(i => i.n === from))
  for (let k = 1; k <= order.length; k++) {
    const cand = order[(at + k) % order.length] as GateItem
    if (cand.status === 'pending') return cand.n
  }
  return from
}

// ids: the items to decide, in this order; absent ones and decided ones are skipped.
function decide($: Ctx, ids: readonly number[], approve: boolean): Promise<void> {
  return serial(async () => {
    const root = await rootOf($)
    const st = clone(await read($, gate))
    let last = st.active
    for (const id of ids) {
      const item = st.items.find(i => i.n === id && i.status === 'pending')
      if (item === undefined) continue
      if (approve) await applyOne($, st, item, root)
      else item.status = 'rejected'
      await cleanup($, root, item)
      last = id
    }
    st.active = nextActive(st, last)
    await update($, gate, () => st)
  })
}

// The pane closed: every undecided tab is rejected.
function rejectPending($: Ctx): Promise<void> {
  return serial(async () => {
    const st = clone(await read($, gate))
    const open = st.items.filter(i => i.status === 'pending')
    if (open.length === 0) return
    const root = await rootOf($)
    for (const it of open) {
      it.status = 'rejected'
      await cleanup($, root, it)
    }
    await update($, gate, () => st)
  })
}

// ------------------------------------------------------------ direct edits

async function guard($: Ctx, e: { tool: string; file_path?: unknown }): Promise<boolean> {
  if (typeof e.file_path !== 'string') return false
  return protectedRel(await rootOf($), e.file_path) !== null
}

// ------------------------------------------------------------ register

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.tool.register({ name: 'doc_gate', description: DESCRIPTION, inputSchema: SCHEMA, isDeferred: false })
    await $.command.register({ name: 'doc-gate', description: '지시 문서 수정 제안 패널 열기/닫기' })
    return next(e)
  })

  // A command the person typed is placed at any width.
  on('command.run', { command: 'doc-gate' }, async $ => {
    try {
      const pending = (await read($, gate)).items.filter(i => i.status === 'pending').length
      if (await syncPlaced($)) {
        // Closing would reject the undecided tabs: only an empty pane closes.
        if (pending > 0) {
          await openPane($)
          return { text: `제안 ${pending}건 대기 중 — 패널로 이동했습니다` }
        }
        await $.ui.close({ id: PANE })
        await update($, gate, g => ({ ...g, placed: false }))
        return { text: '패널을 닫았습니다' }
      }
      if (pending === 0) return { text: '대기 중인 제안이 없습니다' }
      return { text: (await openPane($)) ? `제안 ${pending}건 대기 중 — 패널을 열었습니다` : `제안 ${pending}건 대기 중 — 패널을 열지 못했습니다` }
    } catch (err) {
      return { text: `패널을 열지 못했습니다: ${String(err)}` }
    }
  })

  on('tool.call', { tool: TOOL }, async ($, e) => {
    try {
      return await propose($, e as { edits?: unknown; agentId?: string })
    } catch (err) {
      $.ui.log(`doc-gate: ${String(err)}`, { to: 'debug' })
      return { result: '오류 — 제안을 처리하지 못했습니다(적용 안 함)' }
    }
  })

  // Direct edits of protected files are refused; everything else passes untouched.
  on('tool.call', { tool: 'Edit' }, async ($, e, next) => ((await guard($, e)) ? { deny: MSG.directEdit } : next(e))).catch(
    ($, e, next) => (next.called ? next(e) : { deny: MSG.directEdit }),
  )
  on('tool.call', { tool: 'Write' }, async ($, e, next) => ((await guard($, e)) ? { deny: MSG.directEdit } : next(e))).catch(
    ($, e, next) => (next.called ? next(e) : { deny: MSG.directEdit }),
  )

  // The outcome of decided proposals: one line with the next prompt.
  on('prompt.submit', async ($, e, next) => {
    if (e.command !== undefined || e.isMeta) return next(e)
    try {
      await syncPlaced($)
      const st = await read($, gate)
      const done = st.items.filter(i => i.status !== 'pending' && !i.reported)
      if (done.length === 0) return next(e)
      const line = outcomeLine(done, st.items.filter(i => i.status === 'pending').length)
      await update($, gate, g => ({ ...g, items: g.items.map(i => (i.status !== 'pending' ? { ...i, reported: true } : i)) }))
      return next({ ...e, context: [...(e.context ?? []), line] })
    } catch (err) {
      $.ui.log(`doc-gate: outcome skipped: ${String(err)}`, { to: 'debug' })
      return next(e)
    }
  })

  on('ui.close', async ($, e, next) => {
    const ran = await next(e)
    if (e.id === PANE) {
      // Only the person's close rejects, and only a drawn pane can be closed by hand.
      if (e.origin.kind === 'person') await rejectPending($).catch(() => undefined)
      await update($, gate, g => ({ ...g, placed: false })).catch(() => undefined)
    }
    return ran
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button } = $.ui.resolve(e)
    const st = await read($, gate)
    if (st.items.length === 0) return <Text dimColor>제안이 없습니다.</Text>

    const pending = st.items.filter(i => i.status === 'pending')
    const cur = st.items.find(i => i.n === st.active) ?? (st.items[0] as GateItem)
    const pad = (n: number, w: number): string => String(n).padStart(w, ' ')
    const mark = (i: GateItem): string => (i.status === 'applied' ? '✔ ' : i.status === 'rejected' ? '✘ ' : i.status === 'error' ? '! ' : '')

    const body = (i: GateItem) => {
      const v = i.view
      const w = String(Math.max(i.e, i.s + v.newCount, v.beforeStart + v.before.length + v.after.length + v.oldCount)).length
      const where = i.e < i.s ? `${i.s - 1}행 뒤에 추가` : i.s === i.e ? `${i.s}행` : `${i.s}-${i.e}행`
      return (
        <Box flexDirection="column">
          <Text bold>{`${i.file}  ${where}`}</Text>
          {i.long ? (
            <Box flexDirection="column">
              <Text color="warning">{longSummary(v.oldCount, v.newCount)}</Text>
              {v.oldLines.map((t, k) => (
                <Text color="error">{`- ${pad(i.s + k, w)}  ${t}`}</Text>
              ))}
              {v.oldCount > v.oldLines.length && <Text dimColor>{`  … 이하 ${v.oldCount - v.oldLines.length}행`}</Text>}
              {v.newLines.map((t, k) => (
                <Text color="success">{`+ ${pad(i.s + k, w)}  ${t}`}</Text>
              ))}
              {v.newCount > v.newLines.length && <Text dimColor>{`  … 이하 ${v.newCount - v.newLines.length}행`}</Text>}
              <Text>{`실제 파일: ${i.file}:${i.s}`}</Text>
              <Text>{`제안 파일: ${i.proposedPath ?? `${SCRATCH}/${i.n}-${baseName(i.file)}`}`}</Text>
              <Text dimColor>문단 크기의 수정은 편집기에서 두 파일을 나란히 열어 비교하는 편이 쉽습니다.</Text>
            </Box>
          ) : (
            <Box flexDirection="column">
              {v.before.map((t, k) => (
                <Text dimColor>{`  ${pad(v.beforeStart + k, w)}  ${t}`}</Text>
              ))}
              {v.oldLines.map((t, k) => (
                <Text color="error">{`- ${pad(i.s + k, w)}  ${t}`}</Text>
              ))}
              {v.newLines.map((t, k) => (
                <Text color="success">{`+ ${pad(i.s + k, w)}  ${t}`}</Text>
              ))}
              {v.after.map((t, k) => (
                <Text dimColor>{`  ${pad(i.e + 1 + k, w)}  ${t}`}</Text>
              ))}
            </Box>
          )}
          {i.why !== '' && <Text>{`사유: ${i.why}`}</Text>}
        </Box>
      )
    }

    return (
      <Box flexDirection="column">
        <Box flexWrap="wrap" columnGap={1}>
          {st.items.map(i => {
            const span = spanOf(i)
            const done = i.status !== 'pending'
            return (
              <Button
                key={`tab-${i.n}`}
                label={`${mark(i)}${tabLabel(i.n, i.file, span)}`}
                hotkey={i.n <= 9 ? String(i.n) : undefined}
                variant={i.n === cur.n ? 'primary' : undefined}
                dimColor={done && i.n !== cur.n}
                onPress={() => {
                  void update($, gate, g => ({ ...g, active: i.n }))
                }}
              />
            )
          })}
        </Box>
        <Box flexDirection="column" marginTop={1}>
          {body(cur)}
        </Box>
        <Box marginTop={1} columnGap={1}>
          {cur.status === 'pending' ? (
            <Box columnGap={1}>
              <Button key="approve" label="승인" hotkey="y" variant="primary" autoFocus onPress={() => void decide($, [cur.n], true)} />
              <Button key="reject" label="거절" hotkey="n" onPress={() => void decide($, [cur.n], false)} />
              {pending.length > 1 && (
                <Button key="approve-all" label="전부 승인" hotkey="a" onPress={() => void decide($, pending.map(p => p.n), true)} />
              )}
            </Box>
          ) : cur.status === 'applied' ? (
            <Text color="success">적용됨</Text>
          ) : cur.status === 'rejected' ? (
            <Text color="error">거절됨</Text>
          ) : (
            <Text color="error">{`적용 안 됨: ${cur.note ?? '오류'}`}</Text>
          )}
          {pending.length === 0 && <Text dimColor>모두 결정됨 — 닫아도 됩니다.</Text>}
        </Box>
      </Box>
    )
  })

  // While proposals wait and no pane is drawn, one line says how to open it.
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const st = await read($, gate)
    const n = st.items.filter(i => i.status === 'pending').length
    if (n === 0 || st.placed) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    return (
      <Box>
        <Text bold color="warning">{`지시 문서 수정 제안 ${n}건 대기 — /doc-gate 로 열기`}</Text>
      </Box>
    )
  })
}
