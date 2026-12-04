import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { markDone, setPlan, emptyDoc, paneLines, parse, parseHistory, pathKey, serialise, GATE_DENY, GATE_DENY_AGENT, TASK_DENY } from '../hooks/store'
import type { Doc } from '../hooks/store'

const PANE = {
  plugin: 'open-items',
  component: 'Pane',
  requestId: 'progress',
  props: {
    title: '진행 상황',
    isFocused: false,
    bodyColumns: 40,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 20 },
    view: {},
  },
} as const

const OUTLINE = [
  '요리하기',
  '  재료 사기',
  '  도구 준비하기',
  '  레시피 확인하기',
  '컴퓨터로 놀기',
  '마무리 숙제하기',
  '  수학',
  '  영어',
  '  과학',
  '  국어',
].join('\n')

const seed = (on: unknown, doc: Doc) =>
  (on as (e: string, h: () => unknown) => void)('state.get', () => ({
    value: { value: doc, version: 1 },
  }))

const SURFACES = ['terminal', 'desktop'] as const

test('collapse rules: done parent folded, current parent expanded, others collapsed', async () => {
  const d = markDone(setPlan(emptyDoc(), OUTLINE), '1.1 1.2 1.3 2').doc
  const lines = paneLines(d).map(l => `${'  '.repeat(l.depth)}${l.text}`)
  expect(lines).toEqual([
    '✔ 요리하기 (3/3)',
    '✔ 컴퓨터로 놀기',
    '☐ 마무리 숙제하기 (0/4)',
    '  ▸ 수학',
    '  ☐ 영어',
    '  ☐ 과학',
    '  ☐ 국어',
  ])
  const mid = paneLines(markDone(setPlan(emptyDoc(), OUTLINE), '1.1').doc)
  expect(mid.map(l => l.text)).toEqual(['☐ 요리하기 (1/3)', '✔ 재료 사기', '▸ 도구 준비하기', '☐ 레시피 확인하기', '☐ 컴퓨터로 놀기', '☐ 마무리 숙제하기 (0/4)'])
  expect(mid[2]?.kind).toBe('next')
})

test('older done top-level steps fold into one line', async () => {
  const d = markDone(setPlan(emptyDoc(), Array.from({ length: 8 }, (_, i) => `단계${i + 1}`).join('\n')), '1 2 3 4 5 6').doc
  const t = paneLines(d).map(l => l.text)
  expect(t[0]).toBe('… 완료 3단계')
  expect(t).toContain('✔ 단계4')
  expect(t).not.toContain('✔ 단계3')
  expect(t).toContain('▸ 단계7')
})

test('an empty doc draws the hint', async ($, on) => {
  seed(on, emptyDoc())
  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /열린 항목이 없습니다/ })).toBeDefined()
    await ui.unmount()
  }
})

test('the tree, progress and decisions are drawn', async ($, on) => {
  const d = markDone(setPlan(emptyDoc(), OUTLINE), '1.1 1.2 1.3').doc
  seed(on, { ...d, focus: '집안일', decisions: ['A로 갈까요?'], deferred: ['린트'] })
  for (const surface of SURFACES) {
    const ui = await $.ui.mount({ ...PANE, surface })
    expect((await ui.find({ type: 'Text', text: /계획/ }))?.text).toContain('3/8')
    // The mark is its own pressable (the check); the label is the text beside it.
    expect(await ui.find({ type: 'Text', text: /요리하기 \(3\/3\)/ })).toBeDefined()
    expect((await ui.find({ key: `check:${pathKey(['요리하기'])}` }))?.text).toBe('✔')
    expect(await ui.find({ type: 'Text', text: /컴퓨터로 놀기/ })).toBeDefined()
    expect((await ui.find({ key: `check:${pathKey(['컴퓨터로 놀기'])}` }))?.text).toBe('▸')
    expect(await ui.find({ type: 'Text', text: /사용자 결정 대기 1건/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /1\. A로 갈까요\?/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /미룬 일 1건/ })).toBeDefined()
    await ui.unmount()
  }
})

// An in-memory engine under the plugin: $.state, the session and one plan file.
const FILE = '/proj/OPEN_ITEMS/2026-11-23-abcdef12.md'
const NAME = '2026-11-23-abcdef12.md'
const HIST_FILE = '/proj/OPEN_ITEMS/history/2026-11-23-abcdef12.md'

function world(on: unknown, doc: Doc) {
  const o = on as (e: string, h: (...a: any[]) => unknown) => void
  const files = new Map<string, string>([[FILE, serialise(doc, '\n')]])
  const mem: Record<string, unknown> = { view: doc }
  const ver: Record<string, number> = {}
  o('state.get', (_: unknown, e: { key: string }) => ({ value: { value: mem[e.key], version: ver[e.key] ?? 0 } }))
  o('state.set', (_: unknown, e: { key: string; value: unknown }) => {
    mem[e.key] = e.value
    ver[e.key] = (ver[e.key] ?? 0) + 1
    return { value: { isSet: true, version: ver[e.key] } }
  })
  o('session.root', () => ({ value: '/proj' }))
  o('session.id', () => ({ value: 'abcdef12-0000' }))
  o('session.surfaces', () => ({ value: [] }))
  o('ui.panes', () => ({ value: [] }))
  // The runner may spell a path with a drive letter and backslashes: compare slash-normalised.
  const at = (p: string) => p.split('\\').join('/').replace(/^[A-Za-z]:/, '')
  const isDir = (p: string) => [...files.keys()].some(k => k.startsWith(`${p}/`))
  o('fs.exists', (_: unknown, e: { path: string }) => ({ value: at(e.path) === '/proj/OPEN_ITEMS' || files.has(at(e.path)) || isDir(at(e.path)) }))
  o('fs.list', (_: unknown, e: { path: string }) => {
    const dir = at(e.path)
    const out = new Map<string, string>()
    for (const k of files.keys()) {
      if (!k.startsWith(`${dir}/`)) continue
      const rest = k.slice(dir.length + 1)
      out.set(rest.split('/')[0] as string, rest.includes('/') ? 'dir' : 'file')
    }
    return { value: [...out].map(([name, kind]) => ({ name, kind })) }
  })
  let isBroken = false
  o('fs.read', (_: unknown, e: { path: string }) => {
    if (isBroken) throw new Error('unreadable')
    return { value: files.get(at(e.path)) ?? '' }
  })
  o('fs.write', (_: unknown, e: { path: string; text: string }) => {
    files.set(at(e.path), e.text)
    return { value: undefined }
  })
  o('prompt.submit', (_: unknown, e: { text: string; context?: string[] }) => ({ text: e.text, context: e.context }))
  return {
    mem,
    raw: () => files.get(FILE),
    text: (p: string) => files.get(p) ?? '<missing>',
    has: (p: string) => files.has(p),
    file: () => parse(files.get(FILE) ?? ''),
    history: () => parseHistory(files.get(HIST_FILE) ?? ''),
    put: (p: string, text: string) => files.set(p, text),
    set: (d: Doc) => files.set(FILE, serialise(d, '\n')),
    breakRead: () => {
      isBroken = true
    },
  }
}

// Draws the pane, presses one Button, and returns what a fresh drawing shows. The test engine
// does not redraw a mounted pane on a state write (the real one does), so each press starts anew.
async function pressAndRedraw($: Engine, key: string): Promise<string[]> {
  if (key !== '') {
    const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
    await ui.press({ key })
    await ui.unmount()
  }
  const again = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const t = (await again.findAll({ type: 'Text' })).map(x => x.text ?? '')
  await again.unmount()
  return t
}

const ask = ($: Engine, text: string) => $.prompt.submit({ text, wait: false, origin: { kind: 'composer' } })

const has = (t: string[], s: string): boolean => t.some(x => x.includes(s))

test('pressing +/- overrides the default open state, and the choice persists', async ($, on) => {
  const w = world(on, markDone(setPlan(emptyDoc(), OUTLINE), '1.1').doc)
  const open = (...p: string[]) => `open:${pathKey(p)}`
  const t0 = await pressAndRedraw($, '')
  expect(has(t0, '도구 준비하기')).toBe(true) // default: the current branch is open
  expect(has(t0, '수학')).toBe(false)
  expect(has(await pressAndRedraw($, open('마무리 숙제하기')), '수학')).toBe(true)
  const t2 = await pressAndRedraw($, open('요리하기'))
  expect(has(t2, '도구 준비하기')).toBe(false)
  expect(has(t2, '수학')).toBe(true) // the earlier choice persisted
  expect(w.mem.tree).toEqual({ open: { [pathKey(['마무리 숙제하기'])]: true, [pathKey(['요리하기'])]: false } })
  expect(has(await pressAndRedraw($, open('요리하기')), '도구 준비하기')).toBe(true)
})

test('pressing the folded row shows and hides the done steps', async ($, on) => {
  const outline = Array.from({ length: 6 }, (_, i) => `단계${i + 1}`).join('\n')
  world(on, markDone(setPlan(emptyDoc(), outline), '1 2 3 4 5').doc)
  expect(has(await pressAndRedraw($, ''), '단계1')).toBe(false)
  expect(has(await pressAndRedraw($, 'open:fold'), '단계1')).toBe(true)
  expect(has(await pressAndRedraw($, 'open:fold'), '단계1')).toBe(false)
})

test('pressing a check writes the file; the reminder names it once, then clears', async ($, on) => {
  const w = world(on, setPlan(emptyDoc(), OUTLINE))
  const leaf = `check:${pathKey(['요리하기', '재료 사기'])}`
  // parent: all descendants
  await pressAndRedraw($, `check:${pathKey(['마무리 숙제하기'])}`)
  expect(w.file().plan[2]?.children.every(c => c.isDone)).toBe(true)
  // a leaf checked and unchecked again leaves nothing to tell
  await pressAndRedraw($, leaf)
  expect(w.file().plan[0]?.children[0]?.isDone).toBe(true)
  await pressAndRedraw($, leaf)
  expect(w.file().plan[0]?.children[0]?.isDone).toBe(false)
  const first = await ask($, '다음은?')
  expect((first.context ?? []).filter(c => c.includes('사용자가'))).toEqual(['사용자가 직접 완료 표시: 3 마무리 숙제하기'])
  const second = await ask($, '그다음은?')
  expect((second.context ?? []).some(c => c.includes('사용자가'))).toBe(false)
})

test('unchecking a done parent clears its descendants in the file', async ($, on) => {
  const w = world(on, markDone(setPlan(emptyDoc(), OUTLINE), '1').doc)
  await pressAndRedraw($, `check:${pathKey(['요리하기'])}`)
  expect(w.file().plan[0]?.children.some(c => c.isDone)).toBe(false)
  const r = await ask($, '?')
  expect(r.context).toContain('사용자가 완료 해제: 1 요리하기')
})

test('pressing a decision or a deferred row removes it and reports it', async ($, on) => {
  const w = world(on, { ...setPlan(emptyDoc(), OUTLINE), decisions: ['A로 갈까요?'], deferred: ['린트'] })
  await pressAndRedraw($, 'decision:A로 갈까요?')
  await pressAndRedraw($, 'deferred:린트')
  expect(w.file().decisions).toEqual([])
  expect(w.file().deferred).toEqual([])
  const r = await ask($, '네')
  expect(r.context).toContain('사용자가 직접 결정 대기에서 지움: A로 갈까요? / 사용자가 직접 미룬 일에서 지움: 린트')
})

// The engine under the tools: the answer AskUserQuestion gets.
function tools(on: unknown) {
  const o = on as (e: string, h: (...a: any[]) => unknown) => void
  o('tool.call', (_: unknown, e: Record<string, any>) => ({
    result:
      e.tool === 'AskUserQuestion'
        ? { answers: Object.fromEntries((e.questions ?? []).map((q: { question: string }) => [q.question, '예, 푸시 뒤'])) }
        : {},
  }))
}

// The plan gate: Edit, Write, NotebookEdit and Agent are refused while no step is open
// (a subagent: Edit, Write and NotebookEdit, by its own list).
const callTool = ($: Engine, input: Record<string, unknown>) => $.tool.call(input as never)

// The fake session's root is /proj.
async function inside(_: Engine, rel: string): Promise<string> {
  return `/proj/${rel}`
}

const edit = async ($: Engine, path: string, extra: Record<string, unknown> = {}) =>
  callTool($, { tool: 'Edit', file_path: path, old_string: 'a', new_string: 'b', ...extra })

test('with no open step, Edit, Write, NotebookEdit and Agent are refused', async ($, on) => {
  world(on, emptyDoc())
  tools(on)
  const p = await inside($, 'src/a.ts')
  const r = await edit($, p)
  expect(r.deny).toBe(GATE_DENY)
  expect((await callTool($, { tool: 'Write', file_path: p, content: 'x' })).deny).toBe(GATE_DENY)
  expect((await callTool($, { tool: 'NotebookEdit', notebook_path: await inside($, 'n.ipynb'), new_source: 'x' })).deny).toBe(GATE_DENY)
  expect((await callTool($, { tool: 'Agent', description: 'd', prompt: 'p' })).deny).toBe(GATE_DENY)
})

test('with an open step the call goes through; with every step done it is refused again', async ($, on) => {
  const w = world(on, setPlan(emptyDoc(), OUTLINE))
  tools(on)
  const p = await inside($, 'src/a.ts')
  expect((await edit($, p)).deny).toBeUndefined()
  expect((await callTool($, { tool: 'Agent', description: 'd', prompt: 'p' })).deny).toBeUndefined()
  w.set(markDone(setPlan(emptyDoc(), OUTLINE), '1 2 3').doc)
  expect((await edit($, p)).deny).toBe(GATE_DENY)
})

test('a path outside the root and the OPEN_ITEMS folder are never gated', async ($, on) => {
  world(on, emptyDoc())
  tools(on)
  expect((await edit($, '/somewhere/else/temp.txt')).deny).toBeUndefined()
  expect((await edit($, 'C:\\Users\\x\\AppData\\Local\\Temp\\t.txt')).deny).toBeUndefined()
  expect((await edit($, await inside($, 'OPEN_ITEMS/2026-11-23-abcdef12.md'))).deny).toBeUndefined()
})

test('an unreadable list never locks the session (fails open)', async ($, on) => {
  const w = world(on, emptyDoc())
  tools(on)
  w.breakRead()
  expect((await edit($, await inside($, 'src/a.ts'))).deny).toBeUndefined()
})

// Pressing a mark twice: the row must still be there after the first press, and the second
// press must put it back to [ ] in the file.
const row = (...p: string[]) => `check:${pathKey(p)}`

test('press the same leaf twice: done, then open again', async ($, on) => {
  const w = world(on, setPlan(emptyDoc(), OUTLINE))
  const t1 = await pressAndRedraw($, row('요리하기', '재료 사기'))
  expect(w.file().plan[0]?.children[0]?.isDone).toBe(true)
  expect(has(t1, '재료 사기')).toBe(true)
  const t2 = await pressAndRedraw($, row('요리하기', '재료 사기'))
  expect(w.file().plan[0]?.children[0]?.isDone).toBe(false)
  expect(has(t2, '재료 사기')).toBe(true)
})

test('the last child of a branch stays on screen when its parent becomes done', async ($, on) => {
  const w = world(on, markDone(setPlan(emptyDoc(), OUTLINE), '1.1 1.2').doc)
  const t1 = await pressAndRedraw($, row('요리하기', '레시피 확인하기'))
  expect(w.file().plan[0]?.isDone).toBe(true)
  expect(has(t1, '레시피 확인하기')).toBe(true) // the row the person pressed did not vanish
  const t2 = await pressAndRedraw($, row('요리하기', '레시피 확인하기'))
  expect(w.file().plan[0]?.children[2]?.isDone).toBe(false)
  expect(w.file().plan[0]?.isDone).toBe(false)
  expect(has(t2, '레시피 확인하기')).toBe(true)
})

test('a top-level step pressed twice, also when checking it would fold it away', async ($, on) => {
  const outline = Array.from({ length: 5 }, (_, i) => `단계${i + 1}`).join('\n')
  const w = world(on, markDone(setPlan(emptyDoc(), outline), '2 3 4').doc) // three done: none folded yet
  const t1 = await pressAndRedraw($, row('단계1'))
  expect(w.file().plan[0]?.isDone).toBe(true)
  expect(has(t1, '단계1')).toBe(true) // four done now: the oldest would fold, but not under the finger
  await pressAndRedraw($, row('단계1'))
  expect(w.file().plan[0]?.isDone).toBe(false)
  const t3 = await pressAndRedraw($, row('단계2'))
  expect(w.file().plan[1]?.isDone).toBe(false)
  expect(has(t3, '단계2')).toBe(true)
})

test('a row revealed by unfolding the done steps can be pressed twice', async ($, on) => {
  const outline = Array.from({ length: 6 }, (_, i) => `단계${i + 1}`).join('\n')
  const w = world(on, markDone(setPlan(emptyDoc(), outline), '1 2 3 4 5').doc)
  await pressAndRedraw($, 'open:fold')
  const t1 = await pressAndRedraw($, row('단계1'))
  expect(w.file().plan[0]?.isDone).toBe(false)
  expect(has(t1, '단계1')).toBe(true)
  const t2 = await pressAndRedraw($, row('단계1'))
  expect(w.file().plan[0]?.isDone).toBe(true)
  expect(has(t2, '단계1')).toBe(true)
})

test('a done parent can be pressed back to open, and then a leaf under it', async ($, on) => {
  const w = world(on, markDone(setPlan(emptyDoc(), OUTLINE), '1').doc)
  await pressAndRedraw($, row('요리하기'))
  expect(w.file().plan[0]?.children.some(c => c.isDone)).toBe(false)
  await pressAndRedraw($, row('요리하기'))
  expect(w.file().plan[0]?.children.every(c => c.isDone)).toBe(true)
  const t = await pressAndRedraw($, row('요리하기'))
  expect(has(t, '요리하기')).toBe(true)
})

// ---- subagent lists, history, session end

const texts = async (ui: { findAll: (q: { type: 'Text' }) => Promise<{ text?: string }[]> }) =>
  (await ui.findAll({ type: 'Text' })).map(t => t.text ?? '')

const AGENT_FILE = (id: string) => `/proj/OPEN_ITEMS/agents/abcdef12-${id}.md`
const OPEN_ITEMS = 'mcp__open-items__open_items'
const call = ($: Engine, input: Record<string, unknown>) => $.tool.call({ tool: OPEN_ITEMS, ...input } as never)
const agentCall = ($: Engine, agentId: string, input: Record<string, unknown>) => call($, { agentId, ...input })
const textOf = (r: { result?: unknown }): string => String(r.result)

function agentsWorld(on: unknown, doc: Doc) {
  const w = world(on, doc)
  const o = on as (e: string, h: (...a: any[]) => unknown) => void
  o('agent.spawn', (_: unknown, e: { description: string }) => ({ model: 'm', agentId: e.description === '두번째' ? 'ag2' : 'ag1' }))
  o('session.end', (_: unknown, e: { sessionId: string }) => ({ sessionId: e.sessionId }))
  return w
}

const spawn = ($: Engine, description: string) =>
  $.agent.spawn({ tool_use_id: 't', prompt: 'p', description, subagentType: 'general-purpose', provider: { plugin: 'engine', tier: 'core' }, parentModel: 'm', background: false, fork: false } as never)

const endSession = ($: Engine, reason: string) => $.session.end({ reason, sessionId: 'abcdef12-0000', resume: { id: 'abcdef12-0000' } } as never)

test('a subagent call never touches the main list; it gets its own file, lazily', async ($, on) => {
  const w = agentsWorld(on, setPlan(emptyDoc(), OUTLINE))
  tools(on)
  const before = w.raw()
  const peek = await agentCall($, 'ag1', { show: true })
  expect(textOf(peek)).toContain('계획 없음')
  expect(w.has(AGENT_FILE('ag1'))).toBe(false) // a read creates nothing
  const r = await agentCall($, 'ag1', { plan: '자료 찾기\n요약 쓰기', done: '1' })
  expect(textOf(r)).toBe('진행 1/2 ▸ 2 요약 쓰기 | 결정 0 | 미룸 0')
  expect(w.raw()).toBe(before) // byte-identical
  const agent = parse(w.text(AGENT_FILE('ag1')))
  expect(agent.plan.map(n => [n.text, n.isDone])).toEqual([['자료 찾기', true], ['요약 쓰기', false]])
  // the PM's own call still works on the main list
  await call($, { done: '1.1' })
  expect(w.file().plan[0]?.children[0]?.isDone).toBe(true)
  expect(w.has(AGENT_FILE('ag1'))).toBe(true)
})

// The plan gate for a subagent: Edit, Write and NotebookEdit by the agent's own list.
const agentWrites = (agentId: string, path = '/proj/src/a.ts'): Record<string, unknown>[] => [
  { tool: 'Edit', file_path: path, old_string: 'a', new_string: 'b', agentId },
  { tool: 'Write', file_path: path, content: 'x', agentId },
  { tool: 'NotebookEdit', notebook_path: path, new_source: 'x', agentId },
]
const denies = async ($: Engine, calls: Record<string, unknown>[]): Promise<unknown[]> => {
  const out: unknown[] = []
  for (const c of calls) out.push((await callTool($, c)).deny)
  return out
}
const all = (deny: unknown): unknown[] => [deny, deny, deny]

test('a subagent with no list, an empty list or only finished steps is refused Edit, Write and NotebookEdit; nothing is created', async ($, on) => {
  const w = agentsWorld(on, setPlan(emptyDoc(), OUTLINE)) // the PM has open steps: no help to an agent
  tools(on)
  expect(await denies($, agentWrites('ag1'))).toEqual(all(GATE_DENY_AGENT))
  expect(w.has(AGENT_FILE('ag1'))).toBe(false) // the gate only reads
  w.put(AGENT_FILE('ag2'), '')
  expect(await denies($, agentWrites('ag2'))).toEqual(all(GATE_DENY_AGENT))
  expect(w.text(AGENT_FILE('ag2'))).toBe('')
  await agentCall($, 'ag3', { plan: '가\n나', done: '1 2' })
  expect(await denies($, agentWrites('ag3'))).toEqual(all(GATE_DENY_AGENT))
})

test('a subagent with an open step in its own list goes through; finishing the last step closes it again', async ($, on) => {
  agentsWorld(on, emptyDoc())
  tools(on)
  expect(await denies($, agentWrites('ag1'))).toEqual(all(GATE_DENY_AGENT))
  await agentCall($, 'ag1', { plan: '자료 찾기\n요약 쓰기' })
  expect(await denies($, agentWrites('ag1'))).toEqual(all(undefined))
  await agentCall($, 'ag1', { done: '1' })
  expect(await denies($, agentWrites('ag1'))).toEqual(all(undefined))
  await agentCall($, 'ag1', { done: '2' })
  expect(await denies($, agentWrites('ag1'))).toEqual(all(GATE_DENY_AGENT))
  await agentCall($, 'ag1', { add: '다시' })
  expect(await denies($, agentWrites('ag1'))).toEqual(all(undefined))
})

test('plans do not open each other: agent A, agent B and the main thread are gated by their own lists', async ($, on) => {
  const w = agentsWorld(on, emptyDoc())
  tools(on)
  await agentCall($, 'ag1', { plan: '가' })
  expect(await denies($, agentWrites('ag1'))).toEqual(all(undefined))
  expect(await denies($, agentWrites('ag2'))).toEqual(all(GATE_DENY_AGENT)) // another agent
  expect((await edit($, '/proj/src/a.ts')).deny).toBe(GATE_DENY) // the main thread, its list is empty
  expect(w.file().plan).toEqual([])
  // the other way: the main thread's open step does not open an agent
  await call($, { plan: '메인 일' })
  expect((await edit($, '/proj/src/a.ts')).deny).toBeUndefined()
  expect(await denies($, agentWrites('ag2'))).toEqual(all(GATE_DENY_AGENT))
  // and finishing the agent's steps does not close the main thread
  await agentCall($, 'ag1', { done: '1' })
  expect(await denies($, agentWrites('ag1'))).toEqual(all(GATE_DENY_AGENT))
  expect((await edit($, '/proj/src/a.ts')).deny).toBeUndefined()
})

test('for a subagent: outside the root and OPEN_ITEMS/ are free, .scratch/ is gated, an Agent call goes through', async ($, on) => {
  const w = agentsWorld(on, emptyDoc())
  tools(on)
  expect(await denies($, agentWrites('ag1', '/somewhere/else/temp.txt'))).toEqual(all(undefined))
  expect(await denies($, agentWrites('ag1', 'C:\\Users\\x\\AppData\\Local\\Temp\\t.txt'))).toEqual(all(undefined))
  expect(await denies($, agentWrites('ag1', '/proj/OPEN_ITEMS/agents/abcdef12-ag1.md'))).toEqual(all(undefined))
  expect(await denies($, agentWrites('ag1', '/proj/.scratch/t.txt'))).toEqual(all(GATE_DENY_AGENT))
  expect(await denies($, agentWrites('ag1', '.scratch/t.txt'))).toEqual(all(GATE_DENY_AGENT))
  expect((await callTool($, { tool: 'Agent', description: 'd', prompt: 'p', agentId: 'ag1' })).deny).toBeUndefined()
  expect((await callTool($, { tool: 'Agent', description: 'd', prompt: 'p' })).deny).toBe(GATE_DENY) // the main thread is still gated
  expect(w.has(AGENT_FILE('ag1'))).toBe(false)
})

test('a subagent whose list cannot be read is let through (fails open)', async ($, on) => {
  const w = agentsWorld(on, emptyDoc())
  tools(on)
  w.put(AGENT_FILE('ag1'), serialise(emptyDoc(), '\n')) // readable, this would be a refusal
  expect(await denies($, agentWrites('ag1'))).toEqual(all(GATE_DENY_AGENT))
  w.breakRead()
  expect(await denies($, agentWrites('ag1'))).toEqual(all(undefined))
})

test('a built-in task tool is refused with the same words for the main thread and a subagent; no list changes', async ($, on) => {
  const w = agentsWorld(on, setPlan(emptyDoc(), OUTLINE))
  tools(on)
  const before = w.raw()
  const calls: Record<string, unknown>[] = [
    { tool: 'TaskCreate', subject: '테스트 돌리기', description: '' },
    { tool: 'TaskUpdate', taskId: 't1', status: 'completed' },
    { tool: 'TodoWrite', todos: [{ content: '할 일', status: 'pending', activeForm: '' }] },
  ]
  for (const c of calls) {
    expect((await callTool($, c)).deny).toBe(TASK_DENY)
    expect((await callTool($, { ...c, agentId: 'ag1' })).deny).toBe(TASK_DENY)
  }
  expect(w.raw()).toBe(before)
  expect(w.has(AGENT_FILE('ag1'))).toBe(false)
})

test('two agents keep two lists; adopt is refused for an agent', async ($, on) => {
  const w = agentsWorld(on, emptyDoc())
  tools(on)
  await agentCall($, 'ag1', { plan: '가' })
  await agentCall($, 'ag2', { plan: '나\n다' })
  expect(parse(w.text(AGENT_FILE('ag1'))).plan.map(n => n.text)).toEqual(['가'])
  expect(parse(w.text(AGENT_FILE('ag2'))).plan.map(n => n.text)).toEqual(['나', '다'])
  const r = await agentCall($, 'ag1', { adopt: '2026-11-18-ab12cd34' })
  expect(textOf(r)).toBe('실패: 하위 에이전트는 adopt할 수 없습니다.')
  expect(w.file().plan).toEqual([]) // nothing leaked into the main list
  // the hint for other sessions' lists does not mistake agent files for lists
  const prompt = await ask($, '안녕')
  expect((prompt.context ?? []).some(c => c.includes('이전 목록'))).toBe(false)
})

test('the pane shows subagents below the PM sections and expands one', async ($, on) => {
  agentsWorld(on, setPlan(emptyDoc(), OUTLINE))
  tools(on)
  await spawn($, '자료 조사')
  await agentCall($, 'ag1', { plan: '자료 찾기\n요약 쓰기', done: '1' })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(has(await texts(ui), '하위 에이전트 1명')).toBe(true)
  const row = (await ui.find({ key: 'agent:ag1' }))?.text ?? ''
  expect(row).toContain('자료 조사')
  expect(row).toContain('1/2')
  expect(row).toContain('요약 쓰기')
  expect(has(await texts(ui), '자료 찾기')).toBe(false)
  await ui.unmount()
  expect(has(await pressAndRedraw($, 'agent:ag1'), '자료 찾기')).toBe(true)
})

test('a decision answered with text moves to the record with the answer', async ($, on) => {
  const w = agentsWorld(on, emptyDoc())
  tools(on)
  await call($, { ask: '푸시해도 될까요?\n린트는요?' })
  const r = await call($, { answered: '1: 예, 푸시 뒤\n2' })
  expect(textOf(r)).toBe('결정 0 | 미룸 0')
  const h = w.history().map(x => x.text)
  expect(h).toEqual(['결정 답함: 푸시해도 될까요? → 예, 푸시 뒤', '결정 답함: 린트는요?'])
  expect(w.history()[0]?.at).toMatch(/^\d{4}-\d\d-\d\d \d\d:\d\d$/)
  // AskUserQuestion answered through the dialog
  await $.tool.call({ tool: 'AskUserQuestion', questions: [{ question: 'B로 갈까요?', header: 'B', options: [], multiSelect: false }] } as never)
  expect(w.file().decisions).toEqual([])
  expect(w.history().map(x => x.text)).toContain('결정 답함: B로 갈까요? → 예, 푸시 뒤')
  // a subagent's question does not enter the main list
  await $.tool.call({ tool: 'AskUserQuestion', agentId: 'ag1', questions: [{ question: '서브 질문?', header: 'S', options: [], multiSelect: false }] } as never)
  expect(w.history().map(x => x.text).join()).not.toContain('서브 질문')
})

test('dropped, person-removed and replaced-plan entries all reach the history file; the pane shows none', async ($, on) => {
  const w = agentsWorld(on, { ...markDone(setPlan(emptyDoc(), '가\n나\n다'), '1').doc, decisions: ['A?'], deferred: ['린트', '문서'] })
  tools(on)
  await call($, { undefer: '1' })
  await pressAndRedraw($, 'deferred:문서')
  await pressAndRedraw($, 'decision:A?')
  await call($, { plan: '나\n새것' })
  expect(w.history().map(x => x.text)).toEqual([
    '미룬 일 뺌: 린트',
    '사용자가 지움(미룬 일): 문서',
    '사용자가 지움(결정): A?',
    '완료 단계: 가',
    '빠진 단계: 다',
  ])
  // the pane shows live work only: no row, no Button, no record text
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ key: 'history' })).toBeUndefined()
  expect(has(await texts(ui), '지난 기록')).toBe(false)
  expect(has(await texts(ui), '완료 단계')).toBe(false)
  await ui.unmount()
  // the list file carries no record section; `show` ends with the count and the file
  expect(w.raw()).not.toContain('지난 기록')
  expect(textOf(await call($, { show: true }))).toMatch(/\n지난 기록 5건 → OPEN_ITEMS\/history\/2026-11-23-abcdef12\.md$/)
  expect(textOf(await call($, { show: true }))).not.toContain('완료 단계')
  const rem = await ask($, '다음')
  expect((rem.context ?? []).join('\n')).not.toContain('지난')
})

test('session end: finished agents are folded into the record and cleared; resume keeps them', async ($, on) => {
  const w = agentsWorld(on, emptyDoc())
  tools(on)
  await spawn($, '자료 조사')
  await agentCall($, 'ag1', { plan: '자료 찾기\n요약 쓰기', done: '1' })
  await agentCall($, 'ag2', { plan: '아무것도 안 끝남' })
  await endSession($, 'resume')
  expect(w.text(AGENT_FILE('ag1'))).not.toBe('')
  expect(w.history()).toEqual([])
  await endSession($, 'clear')
  expect(w.history().map(x => x.text)).toEqual(['에이전트 자료 조사: 자료 찾기'])
  expect(w.text(AGENT_FILE('ag1'))).toBe('')
  expect(w.text(AGENT_FILE('ag2'))).toBe('')
  expect(w.mem.agents).toEqual({})
})

// ---- history lives in its own file

const LEGACY = [
  '# 진행 상황',
  '',
  '## 지금 하던 일',
  '',
  '## 계획',
  '- [ ] 요리하기',
  '',
  '## 사용자 결정 대기',
  '',
  '## 미룬 일',
  '',
  '## 지난 기록',
  '- [2026-11-20 10:00] 결정 답함: 옛 질문 → 예',
  '- [2026-11-21 11:30] 빠진 단계: 옛 단계',
  '',
].join('\n')

test('an old list file with the section: a read creates nothing, the first write moves the lines out', async ($, on) => {
  const w = agentsWorld(on, emptyDoc())
  tools(on)
  w.put(FILE, LEGACY)
  // read paths: show and the pane
  const shown = textOf(await call($, { show: true }))
  expect(shown).toContain('요리하기')
  expect(shown).not.toContain('지난 기록') // no count line while the history file does not exist
  expect(w.has(HIST_FILE)).toBe(false)
  expect(w.raw()).toBe(LEGACY)
  await pressAndRedraw($, '')
  expect(w.raw()).toBe(LEGACY)
  // write path
  await call($, { focus: '집안일' })
  expect(w.raw()).not.toContain('지난 기록')
  expect(w.file().focus).toBe('집안일')
  expect(w.file().plan.map(n => n.text)).toEqual(['요리하기'])
  expect(w.history()).toEqual([
    { at: '2026-11-20 10:00', text: '결정 답함: 옛 질문 → 예' },
    { at: '2026-11-21 11:30', text: '빠진 단계: 옛 단계' },
  ])
  // new lines follow the migrated ones
  await call($, { ask: '새 질문?' })
  await call($, { answered: '1: 응' })
  expect(w.history().map(h => h.text)).toEqual(['결정 답함: 옛 질문 → 예', '빠진 단계: 옛 단계', '결정 답함: 새 질문? → 응'])
  expect(textOf(await call($, { show: true }))).toMatch(/\n지난 기록 3건 → OPEN_ITEMS\/history\/2026-11-23-abcdef12\.md$/)
})

test('adopt carries the adopted list history along, from its file and from an old section', async ($, on) => {
  const w = agentsWorld(on, emptyDoc())
  tools(on)
  const SRC = '/proj/OPEN_ITEMS/2026-11-18-ab12cd34.md'
  const SRC_HIST = '/proj/OPEN_ITEMS/history/2026-11-18-ab12cd34.md'
  w.put(SRC, LEGACY)
  w.put(SRC_HIST, '# 지난 기록\n- [2026-11-22 09:00] 미룬 일 뺌: 린트\n')
  await call($, { ask: '여기 질문?' })
  await call($, { answered: '1' }) // this session already has a record line of its own
  // the session list is blank again, so adopt is allowed
  const r = await call($, { adopt: 'ab12cd34' })
  expect(textOf(r)).toContain('이어받음')
  expect(w.file().plan.map(n => n.text)).toEqual(['요리하기'])
  expect(w.raw()).not.toContain('지난 기록')
  expect(w.history().map(h => h.text)).toEqual(['결정 답함: 여기 질문?', '결정 답함: 옛 질문 → 예', '빠진 단계: 옛 단계', '미룬 일 뺌: 린트'])
  expect(w.text(SRC_HIST)).toBe('') // the source record is emptied like its list
})

test('an agent answering its own item leaves a tagged line in the main history file', async ($, on) => {
  const w = agentsWorld(on, emptyDoc())
  tools(on)
  await spawn($, '자료 조사')
  await agentCall($, 'ag1', { ask: '범위는?' })
  await agentCall($, 'ag1', { answered: '1: 전체' })
  expect(w.history().map(h => h.text)).toEqual(['[에이전트 자료 조사] 결정 답함: 범위는? → 전체'])
  expect(w.text(AGENT_FILE('ag1'))).not.toContain('지난 기록')
  expect(textOf(await agentCall($, 'ag1', { show: true }))).not.toContain('지난 기록') // an agent's show has no main-history line
})

test('/open-items ends with the count and file, and "history" prints the last lines', async ($, on) => {
  const w = agentsWorld(on, emptyDoc())
  tools(on)
  const o = on as (e: string, h: (...a: any[]) => unknown) => void
  o('command.register', () => ({ value: { command: 'open-items' } }))
  for (let i = 1; i <= 25; i++) {
    await call($, { ask: `질문${i}?` })
    await call($, { answered: '1' })
  }
  expect(w.history().length).toBe(25)
  const run = (args: string) => $.command.run({ command: 'open-items', args, origin: { kind: 'composer' }, presentation: { layout: 'main', columns: 100 } } as never)
  const hist = String((await run('history')).text)
  const lines = hist.split('\n')
  expect(lines.length).toBe(21)
  expect(lines[0]).toContain('질문6?')
  expect(lines[19]).toContain('질문25?')
  expect(lines[20]).toBe('지난 기록 25건 → OPEN_ITEMS/history/2026-11-23-abcdef12.md')
})

test('/open-items is registered with the dim hint [history]', async ($, on) => {
  agentsWorld(on, emptyDoc())
  tools(on)
  const o = on as (e: string, h: (...a: any[]) => unknown) => void
  const seen: Record<string, unknown>[] = []
  o('tool.register', () => ({ value: { tool: 'open_items' } }))
  o('session.start', () => ({ cwd: '/proj' }))
  o('command.register', (_: unknown, e: Record<string, unknown>) => {
    seen.push(e)
    return { value: { command: 'open-items' } }
  })
  await ($.session as any).start({ sessionId: 'abcdef12-0000', cwd: '/proj' })
  const reg = seen.find(e => e.name === 'open-items')
  expect(reg?.argumentHint).toBe('[history]')
})

// ---- Turn-end check ----

type Judge = { calls: number; last?: Record<string, any>; below: Record<string, unknown> }

// Stands in for the engine's model call; `reply` is what the model answers (text), or a function giving the whole result.
function judge(on: unknown, reply: string | (() => unknown)): Judge {
  const o = on as (e: string, h: (...a: any[]) => unknown) => void
  const j: Judge = { calls: 0, below: {} }
  // The bottom of the Stop chain: what the settings hooks beneath would answer.
  o('classic.Stop', () => j.below)
  o('model.complete', (_: unknown, e: Record<string, any>) => {
    j.calls++
    j.last = e
    const r = typeof reply === 'function' ? reply() : { isAnswered: true, text: reply, usage: { input_tokens: 1, output_tokens: 1, cache_read_input_tokens: 0, cache_creation_input_tokens: 0 } }
    return { value: r }
  })
  return j
}

const YES = '{"needs_decision": true, "question": "A로 갈까요?"}'
const NO = '{"needs_decision": false, "question": ""}'
const stop = ($: Engine, extra: Record<string, unknown> = {}) =>
  $.classic.Stop({ stop_hook_active: false, last_assistant_message: '분석을 마쳤습니다. A로 갈까요?', ...extra } as never) as Promise<{ block?: string; additionalContext?: string[] }>
const recorded = (w: { mem: Record<string, unknown> }): boolean | undefined => (w.mem.check as { isRecorded?: boolean } | undefined)?.isRecorded

test('check: a reply that asks, with nothing recorded, is judged and sent back once', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, YES)
  const r = await stop($)
  expect(j.calls).toBe(1)
  expect(r.block).toBe('방금 답에 사용자 결정 요청이 있는데 결정 대기에 올리지 않았습니다: "A로 갈까요?". open_items의 ask로 올린 뒤 끝내세요. 결정 요청이 아니면 그대로 끝내세요.')
  expect(j.last?.model).toBe('haiku')
  expect(typeof j.last?.timeoutMs).toBe('number')
  expect(String(j.last?.prompt)).toBe('<assistant_message>\n분석을 마쳤습니다. A로 갈까요?\n</assistant_message>')
  expect(String(j.last?.system)).toContain('needs_decision')
})

test('check: only the last 1500 characters reach the judge', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, NO)
  await stop($, { last_assistant_message: `${'가'.repeat(2000)}끝` })
  expect(String(j.last?.prompt)).toBe(`<assistant_message>\n${'가'.repeat(1499)}끝\n</assistant_message>`)
})

test('check: a verdict of no passes, returning what the hooks beneath returned', async ($, on) => {
  world(on, emptyDoc())
  judge(on, NO).below = { additionalContext: ['아래 훅'] }
  const r = await stop($)
  expect(r.block).toBeUndefined()
  expect(r.additionalContext).toEqual(['아래 훅'])
})

test('check: a block from a hook beneath is left as it is, and no model call is made', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, YES)
  j.below = { block: '다른 훅의 이유' }
  const r = await stop($)
  expect(r.block).toBe('다른 훅의 이유')
  expect(j.calls).toBe(0)
})

test('check: our block keeps what the hooks beneath returned', async ($, on) => {
  world(on, emptyDoc())
  judge(on, YES).below = { additionalContext: ['아래 훅'] }
  const r = await stop($)
  expect(r.block).toContain('A로 갈까요?')
  expect(r.additionalContext).toEqual(['아래 훅'])
})

test('check: ask recorded by the tool this turn means no model call', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, YES)
  await call($, { ask: 'A로 갈까요?' })
  const r = await stop($)
  expect(r.block).toBeUndefined()
  expect(j.calls).toBe(0)
})

test('check: AskUserQuestion this turn means no model call', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, YES)
  tools(on)
  await $.tool.call({ tool: 'AskUserQuestion', questions: [{ question: 'B로 갈까요?', header: 'B', options: [], multiSelect: false }] } as never)
  const r = await stop($)
  expect(r.block).toBeUndefined()
  expect(j.calls).toBe(0)
})

test('check: a tool call without ask, or with an empty ask, is judged', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, YES)
  await call($, { focus: '집안일' })
  await call($, { ask: '  ' })
  const r = await stop($)
  expect(j.calls).toBe(1)
  expect(r.block).toContain('A로 갈까요?')
})

test('check: a subagent recording its own ask does not count for the main turn', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, YES)
  await agentCall($, 'ag1', { ask: '서브 질문?' })
  const r = await stop($)
  expect(j.calls).toBe(1)
  expect(r.block).toBeDefined()
})

test('check: a subagent stop, a continued stop and an empty reply never call the model', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, YES)
  expect((await stop($, { agent_id: 'ag1' })).block).toBeUndefined()
  expect((await stop($, { stop_hook_active: true })).block).toBeUndefined()
  expect((await stop($, { last_assistant_message: '  \n' })).block).toBeUndefined()
  expect((await stop($, { last_assistant_message: undefined })).block).toBeUndefined()
  expect(j.calls).toBe(0)
})

test('check: a failed, cut-off, garbled or non-boolean judge lets the turn end', async ($, on) => {
  world(on, emptyDoc())
  let reply: unknown = {}
  const j = judge(on, () => reply)
  const cases = [
    { isAnswered: false, reason: 'api-error', usage: {} },
    { isAnswered: false, reason: 'aborted', usage: {} },
    { isAnswered: true, text: '모르겠습니다', usage: {} },
    { isAnswered: true, text: '{"needs_decision": "yes", "question": "x"}', usage: {} },
    { isAnswered: true, text: '{"needs_decision": 1}', usage: {} },
    { isAnswered: true, text: '{"question": "x"}', usage: {} },
    { isAnswered: true, text: '{not json}', usage: {} },
    { isAnswered: true, text: '[true]', usage: {} },
  ]
  for (const r of cases) {
    reply = r
    expect((await stop($)).block).toBeUndefined()
  }
  expect(j.calls).toBe(cases.length)
})

test('check: a model call that throws lets the turn end', async ($, on) => {
  world(on, emptyDoc())
  judge(on, () => {
    throw new Error('boom')
  })
  expect((await stop($)).block).toBeUndefined()
})

test('check: a JSON verdict inside a code fence is read, its question on one line', async ($, on) => {
  world(on, emptyDoc())
  judge(on, '```json\n{"needs_decision": true, "question": "  A로\\n 갈까요?  "}\n```')
  expect((await stop($)).block).toContain('"A로 갈까요?"')
})

test('check: the flag resets at the next prompt that starts a turn, not at one delivered into a running turn', async ($, on) => {
  const w = world(on, emptyDoc())
  const j = judge(on, YES)
  await call($, { ask: 'A로 갈까요?' })
  await $.prompt.submit({ text: '실행 중에 보냄', wait: false, origin: { kind: 'composer' }, turnId: 't1' } as never)
  expect(recorded(w)).toBe(true)
  expect((await stop($)).block).toBeUndefined()
  expect(j.calls).toBe(0)
  await ask($, '다음 질문')
  expect(recorded(w)).toBe(false)
  expect((await stop($)).block).toBeDefined()
  expect(j.calls).toBe(1)
})

test('check: after a block, a turn that records says nothing at the next prompt', async ($, on) => {
  world(on, emptyDoc())
  judge(on, YES)
  expect((await stop($)).block).toBeDefined()
  // the continued turn: same turn, no prompt.submit; the model records and stops again
  await call($, { ask: 'A로 갈까요?' })
  expect((await stop($, { stop_hook_active: true })).block).toBeUndefined()
  expect(((await ask($, '네')).context ?? []).join(' ')).not.toContain('[결정 대기 누락]')
})

test('check: after a block, a turn that still recorded nothing gets one line at the next prompt, once', async ($, on) => {
  world(on, emptyDoc())
  judge(on, YES)
  expect((await stop($)).block).toBeDefined()
  expect((await stop($, { stop_hook_active: true })).block).toBeUndefined()
  const r = await ask($, '네')
  expect(r.context).toEqual(['[결정 대기 누락] 지난 답의 결정 요청이 결정 대기에 올라가지 않았습니다: "A로 갈까요?". open_items의 ask로 올리세요.'])
  expect((await ask($, '또')).context ?? []).toEqual([])
})

test('check: a verdict of no leaves no note for the next prompt', async ($, on) => {
  world(on, emptyDoc())
  judge(on, NO)
  await stop($)
  expect((await ask($, '네')).context ?? []).toEqual([])
})

// ---- Pending decisions are shown to the judge ----

const PENDING_NOTE = 'The user message may also hold <pending_decisions>'
const withPending = (...t: string[]): Doc => ({ ...emptyDoc(), decisions: t })

test('check: pending decisions reach the judge prompt, and a system paragraph says what to do with them', async ($, on) => {
  world(on, withPending('A로 갈까요?', 'B를 지워도 될까요?'))
  const j = judge(on, NO)
  await stop($, { last_assistant_message: '기다리는 결정 2건이 있습니다.' })
  expect(String(j.last?.prompt)).toBe('<pending_decisions>\n- A로 갈까요?\n- B를 지워도 될까요?\n</pending_decisions>\n<assistant_message>\n기다리는 결정 2건이 있습니다.\n</assistant_message>')
  expect(String(j.last?.system)).toContain(PENDING_NOTE)
  expect(String(j.last?.system)).toContain('needs_decision = true only for such a request')
})

test('check: with no pending decision the prompt and system are exactly as measured', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, NO)
  await stop($)
  expect(String(j.last?.prompt)).toBe('<assistant_message>\n분석을 마쳤습니다. A로 갈까요?\n</assistant_message>')
  expect(String(j.last?.system)).not.toContain('pending_decisions')
})

test('check: a reply that only restates pending decisions is not sent back; a new question beside them is', async ($, on) => {
  world(on, withPending('A로 갈까요?'))
  let verdict = NO
  const j = judge(on, () => ({ isAnswered: true, text: verdict, usage: {} }))
  expect((await stop($, { last_assistant_message: '기다리는 결정 1건(A로 갈까요?)에 답해 주세요.' })).block).toBeUndefined()
  verdict = '{"needs_decision": true, "question": "C를 배포할까요?"}'
  const r = await stop($, { last_assistant_message: 'A는 대기 중입니다. 그리고 C를 배포할까요?' })
  expect(r.block).toContain('"C를 배포할까요?"')
  expect(String(j.last?.prompt)).toContain('- A로 갈까요?')
  expect(String(j.last?.prompt)).toContain('C를 배포할까요?')
})

test('check: the pending list is capped in count and length', async ($, on) => {
  world(on, withPending(...Array.from({ length: 12 }, (_, i) => `결정${i + 1} ${'가'.repeat(200)}`)))
  const j = judge(on, NO)
  await stop($)
  const lines = String(j.last?.prompt).split('\n').filter(l => l.startsWith('- '))
  expect(lines.length).toBe(11)
  expect(lines[0]?.length).toBe(2 + 120)
  expect(lines[10]).toBe('- (+2 more)')
})

test('check: an unreadable list is judged without the pending part', async ($, on) => {
  const w = world(on, withPending('A로 갈까요?'))
  const j = judge(on, NO)
  w.breakRead()
  await stop($)
  expect(j.calls).toBe(1)
  expect(String(j.last?.prompt)).toBe('<assistant_message>\n분석을 마쳤습니다. A로 갈까요?\n</assistant_message>')
})

// ---- Unverified items of a subagent's report ----

const report = ($: Engine, text: string, extra: Record<string, unknown> = {}) =>
  $.agent.report({ agentId: 'ag1xyz999', subagentType: 'general-purpose', provider: { plugin: 'engine', tier: 'core' }, status: 'completed', text, ...extra } as never) as Promise<{ text?: string }>
const REPORT = '끝냈습니다.\n\n## Unverified\n- 설치된 범위 로딩\n- 관리형 환경\n'
const NOTE_BLOCK = '하위 에이전트 ag1xyz의 보고에 확인하지 못한 항목이 2건 있습니다(설치된 범위 로딩 / 관리형 환경…). 항목마다 직접 확인하거나, 사용자에게 넘기거나, 감수한다고 적어 open_items에 올린 뒤 끝내세요.'
// The bottom of the report chain: the engine delivers the text as it came.
const reports = (on: unknown) => (on as (e: string, h: (...a: any[]) => unknown) => void)('agent.report', (_: unknown, e: { text: string }) => ({ text: e.text }))

test('report: a report with unverified items passes through unchanged and leaves a note; the next stop blocks once, naming them', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, NO)
  reports(on)
  const out = await report($, REPORT)
  expect(out.text).toBe(REPORT)
  const r = await stop($)
  expect(r.block).toBe(NOTE_BLOCK)
  expect(j.calls).toBe(1) // the decision judge still runs; the note itself needs no model
  expect((await stop($, { stop_hook_active: true })).block).toBeUndefined()
  // the same note does not block again, in a later turn either
  await ask($, '네')
  expect((await stop($)).block).toBeUndefined()
})

test('report: a note blocks without any model call when the reply recorded a decision', async ($, on) => {
  world(on, emptyDoc())
  const j = judge(on, YES)
  reports(on)
  await call($, { ask: 'A로 갈까요?' }) // recorded this turn, then the report arrives
  await report($, REPORT)
  const r = await stop($)
  expect(r.block).toBe(NOTE_BLOCK)
  expect(j.calls).toBe(0)
})

test('report: a note and a decision request give one block carrying both messages', async ($, on) => {
  world(on, emptyDoc())
  judge(on, YES)
  reports(on)
  await report($, REPORT)
  const r = await stop($)
  expect(r.block).toBe(`${NOTE_BLOCK}\n방금 답에 사용자 결정 요청이 있는데 결정 대기에 올리지 않았습니다: "A로 갈까요?". open_items의 ask로 올린 뒤 끝내세요. 결정 요청이 아니면 그대로 끝내세요.`)
})

test('report: plan, add, ask or defer by the main thread clears the note; done, answered, show and an agent do not', async ($, on) => {
  world(on, setPlan(emptyDoc(), OUTLINE))
  judge(on, NO)
  reports(on)
  for (const field of [{ show: true }, { done: '1.1' }, { answered: '1' }]) {
    await report($, REPORT)
    await call($, field)
    expect((await stop($)).block).toBe(NOTE_BLOCK)
    await ask($, '다음') // clears the told note
  }
  await report($, REPORT)
  await agentCall($, 'ag1', { plan: '서브 계획' })
  expect((await stop($)).block).toBe(NOTE_BLOCK)
  await ask($, '다음')
  for (const field of [{ plan: '새 계획' }, { add: '새 단계' }, { ask: '질문?' }, { defer: '나중에' }]) {
    await report($, REPORT)
    await call($, field)
    expect((await stop($)).block).toBeUndefined()
  }
})

test('report: a report with no section, an empty or "none" section, or one for another agent makes no note', async ($, on) => {
  const w = world(on, emptyDoc())
  judge(on, NO)
  reports(on)
  await report($, '끝냈습니다.')
  await report($, '## Unverified\n- none\n')
  await report($, '## 확신하지 못하는 것\n\n## 다음\n- x\n')
  await report($, REPORT, { parentAgentId: 'parent1' })
  expect(((w.mem.check ?? { reports: [] }) as { reports?: unknown[] }).reports ?? []).toEqual([])
  expect((await stop($)).block).toBeUndefined()
})

test('report: several agents give one message listing them; one agent twice keeps its newest note', async ($, on) => {
  world(on, emptyDoc())
  judge(on, NO)
  reports(on)
  await report($, REPORT)
  await report($, '## 미확인\n- 하나\n', { agentId: 'bbbccc111' })
  await report($, '## 미확인\n- 하나\n- 둘\n- 셋\n', { agentId: 'bbbccc111' })
  const r = await stop($)
  expect(r.block).toBe('하위 에이전트 보고에 확인하지 못한 항목이 있습니다: ag1xyz 2건(설치된 범위 로딩…), bbbccc 3건(하나…). 항목마다 직접 확인하거나, 사용자에게 넘기거나, 감수한다고 적어 open_items에 올린 뒤 끝내세요.')
})

test('report: a note told but still not on the board gets one line at the next prompt; a note told and then cleared gets none', async ($, on) => {
  world(on, emptyDoc())
  judge(on, NO)
  reports(on)
  await report($, REPORT)
  expect((await stop($)).block).toBe(NOTE_BLOCK)
  const r = await ask($, '네')
  expect(r.context?.join('\n')).toContain('[확인 못한 항목 미처리] 하위 에이전트 ag1xyz 2건')
  expect((await ask($, '또')).context?.join('\n') ?? '').not.toContain('[확인 못한 항목 미처리]')
  await report($, REPORT)
  expect((await stop($)).block).toBe(NOTE_BLOCK)
  await call($, { add: '확인 항목 처리' })
  expect((await ask($, '네')).context?.join('\n') ?? '').not.toContain('[확인 못한 항목 미처리]')
})

test('report: a note that was not told yet survives the next prompt', async ($, on) => {
  world(on, emptyDoc())
  judge(on, NO)
  reports(on)
  await report($, REPORT)
  await ask($, '다른 이야기')
  expect((await stop($)).block).toBe(NOTE_BLOCK)
})

test('report: a subagent stop never blocks on a note', async ($, on) => {
  world(on, emptyDoc())
  judge(on, NO)
  reports(on)
  await report($, REPORT)
  expect((await stop($, { agent_id: 'ag1' })).block).toBeUndefined()
})

test('report: a report that arrives while the judge runs is still caught by that stop', async ($, on) => {
  world(on, emptyDoc())
  reports(on)
  const o = on as (e: string, h: (...a: any[]) => unknown) => void
  o('classic.Stop', () => ({}))
  o('model.complete', async () => {
    await report($, REPORT)
    return { value: { isAnswered: true, text: NO, usage: {} } }
  })
  expect((await stop($)).block).toBe(NOTE_BLOCK)
})

test('the tool takes remove and undefer; the old drop answers with a hint and changes nothing', async ($, on) => {
  const w = agentsWorld(on, { ...setPlan(emptyDoc(), '가\n나\n다'), deferred: ['린트'] })
  tools(on)
  expect(textOf(await call($, { remove: '2' }))).toBe('진행 0/2 ▸ 1 가 | 결정 0 | 미룸 1')
  expect(textOf(await call($, { drop: '1' }))).toContain('오류: drop은 이름이 바뀌었습니다 — 계획 단계는 remove, 미룬 일은 undefer')
  expect(w.file().deferred).toEqual(['린트'])
  expect(textOf(await call($, { undefer: '1' }))).toBe('진행 0/2 ▸ 1 가 | 결정 0 | 미룸 0')
  expect(w.history().map(x => x.text)).toEqual(['빠진 단계: 나', '미룬 일 뺌: 린트'])
})
